#include <linux/atomic.h>
#include <linux/delay.h>
#include <linux/i2c.h>
#include <linux/jiffies.h>
#include <linux/kfifo.h>
#include <linux/ktime.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/poll.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/uaccess.h>
#include <linux/version.h>
#include <linux/workqueue.h>

#include "rat_monitor_ioctl.h"

#define MLX90640_REG_RAM 0x0400
#define MLX90640_REG_EEPROM 0x2400
#define MLX90640_REG_STATUS 0x8000
#define MLX90640_REG_CONTROL 0x800d

#define MLX90640_STATUS_DATA_READY BIT(3)
#define MLX90640_STATUS_SUBPAGE BIT(0)
#define MLX90640_STATUS_CLEAR_MASK 0xffcf
#define MLX90640_CONTROL_REFRESH_MASK 0x0380
#define MLX90640_CONTROL_REFRESH_SHIFT 7

#define MLX90640_MAX_WORDS_PER_TRANSFER 32
#define MLX90640_I2C_RETRIES 3
#define MLX90640_FIFO_DEPTH 16

struct rat_mlx90640_dev {
    struct i2c_client *client;
    struct miscdevice miscdev;
    struct delayed_work capture_work;
    struct mutex io_lock;
    spinlock_t fifo_lock;
    wait_queue_head_t read_queue;
    struct kfifo frame_fifo;
    struct rat_mlx90640_eeprom eeprom;
    atomic64_t frames_captured;
    atomic64_t frames_dropped;
    atomic64_t i2c_errors;
    atomic64_t integrity_errors;
    u32 sequence;
    u8 refresh_rate_code;
    bool stopping;
};

static unsigned int mlx90640_frame_period_ms(u8 refresh_rate_code)
{
    static const unsigned int periods[] = { 2000, 1000, 500, 250, 125, 63, 32, 16 };

    return periods[refresh_rate_code & 0x07];
}

static unsigned int mlx90640_poll_period_ms(struct rat_mlx90640_dev *dev)
{
    return max(5U, mlx90640_frame_period_ms(dev->refresh_rate_code) / 8U);
}

/* MLX90640 uses a 16-bit big-endian register address and 16-bit big-endian data. */
static int mlx90640_read_chunk(struct rat_mlx90640_dev *dev, u16 reg,
                               u16 *dst, size_t words)
{
    struct i2c_msg msgs[2];
    u8 addr[2] = { reg >> 8, reg & 0xff };
    u8 rx[MLX90640_MAX_WORDS_PER_TRANSFER * 2];
    int attempt;
    int ret;
    size_t i;

    if (!words || words > MLX90640_MAX_WORDS_PER_TRANSFER)
        return -EINVAL;

    msgs[0].addr = dev->client->addr;
    msgs[0].flags = 0;
    msgs[0].len = sizeof(addr);
    msgs[0].buf = addr;
    msgs[1].addr = dev->client->addr;
    msgs[1].flags = I2C_M_RD;
    msgs[1].len = words * 2;
    msgs[1].buf = rx;

    for (attempt = 0; attempt < MLX90640_I2C_RETRIES; attempt++) {
        ret = i2c_transfer(dev->client->adapter, msgs, ARRAY_SIZE(msgs));
        if (ret == ARRAY_SIZE(msgs)) {
            for (i = 0; i < words; i++)
                dst[i] = ((u16)rx[i * 2] << 8) | rx[i * 2 + 1];
            return 0;
        }

        if (ret >= 0)
            ret = -EIO;
        usleep_range(1000U << attempt, 2000U << attempt);
    }

    atomic64_inc(&dev->i2c_errors);
    return ret;
}

static int mlx90640_read_words(struct rat_mlx90640_dev *dev, u16 reg,
                               u16 *dst, size_t words)
{
    size_t offset = 0;
    int ret;

    while (offset < words) {
        size_t chunk = min_t(size_t, MLX90640_MAX_WORDS_PER_TRANSFER,
                             words - offset);

        ret = mlx90640_read_chunk(dev, reg + offset, dst + offset, chunk);
        if (ret)
            return ret;
        offset += chunk;
    }

    return 0;
}

static int mlx90640_write_word(struct rat_mlx90640_dev *dev, u16 reg, u16 value)
{
    u8 tx[4] = { reg >> 8, reg & 0xff, value >> 8, value & 0xff };
    int attempt;
    int ret = -EIO;

    for (attempt = 0; attempt < MLX90640_I2C_RETRIES; attempt++) {
        ret = i2c_master_send(dev->client, tx, sizeof(tx));
        if (ret == sizeof(tx))
            return 0;
        if (ret >= 0)
            ret = -EIO;
        usleep_range(1000U << attempt, 2000U << attempt);
    }

    atomic64_inc(&dev->i2c_errors);
    return ret;
}

static int mlx90640_set_refresh_rate_locked(struct rat_mlx90640_dev *dev, u8 code)
{
    u16 control;
    u16 verify;
    int ret;

    if (code > 7)
        return -EINVAL;

    ret = mlx90640_read_words(dev, MLX90640_REG_CONTROL, &control, 1);
    if (ret)
        return ret;

    control &= ~MLX90640_CONTROL_REFRESH_MASK;
    control |= (u16)code << MLX90640_CONTROL_REFRESH_SHIFT;

    ret = mlx90640_write_word(dev, MLX90640_REG_CONTROL, control);
    if (ret)
        return ret;

    ret = mlx90640_read_words(dev, MLX90640_REG_CONTROL, &verify, 1);
    if (ret)
        return ret;
    if ((verify & MLX90640_CONTROL_REFRESH_MASK) !=
        (control & MLX90640_CONTROL_REFRESH_MASK))
        return -EIO;

    dev->refresh_rate_code = code;
    return 0;
}

static bool mlx90640_frame_integrity_ok(const u16 *words)
{
    size_t i;
    unsigned int plausible = 0;

    for (i = 0; i < 832; i++) {
        if (words[i] != 0x0000 && words[i] != 0xffff && words[i] != 0x7fff)
            plausible++;
    }

    /* Reject disconnected/all-fill reads while allowing legitimate zero pixels. */
    return plausible > 700;
}

static int mlx90640_capture_frame_locked(struct rat_mlx90640_dev *dev,
                                         struct rat_mlx90640_raw_frame *frame)
{
    u16 status;
    u16 clear_status;
    u16 control;
    int ret;

    ret = mlx90640_read_words(dev, MLX90640_REG_STATUS, &status, 1);
    if (ret)
        return ret;
    if (!(status & MLX90640_STATUS_DATA_READY))
        return -EAGAIN;

    clear_status = status & MLX90640_STATUS_CLEAR_MASK;
    ret = mlx90640_write_word(dev, MLX90640_REG_STATUS, clear_status);
    if (ret)
        return ret;

    ret = mlx90640_read_words(dev, MLX90640_REG_RAM, frame->words, 832);
    if (ret)
        return ret;

    ret = mlx90640_read_words(dev, MLX90640_REG_CONTROL, &control, 1);
    if (ret)
        return ret;

    frame->magic = RAT_MLX90640_MAGIC;
    frame->version = RAT_MLX90640_ABI_VERSION;
    frame->sequence = ++dev->sequence;
    frame->word_count = RAT_MLX90640_FRAME_WORDS;
    frame->timestamp_ns = ktime_get_ns();
    frame->status = 0;
    frame->status_register = status;
    frame->control_register = control;
    frame->subpage = status & MLX90640_STATUS_SUBPAGE;
    frame->flags = RAT_MLX90640_FRAME_DATA_READY;
    frame->words[832] = control;
    frame->words[833] = frame->subpage;

    if (mlx90640_frame_integrity_ok(frame->words)) {
        frame->flags |= RAT_MLX90640_FRAME_INTEGRITY_OK;
    } else {
        frame->status = -EBADMSG;
        atomic64_inc(&dev->integrity_errors);
        return -EBADMSG;
    }

    return 0;
}

static void mlx90640_fifo_push(struct rat_mlx90640_dev *dev,
                               struct rat_mlx90640_raw_frame *frame)
{
    unsigned long irq_flags;
    unsigned int dropped;

    spin_lock_irqsave(&dev->fifo_lock, irq_flags);
    if (kfifo_avail(&dev->frame_fifo) < sizeof(*frame)) {
        dropped = kfifo_len(&dev->frame_fifo) / sizeof(*frame);
        kfifo_reset(&dev->frame_fifo);
        atomic64_add(dropped, &dev->frames_dropped);
        frame->flags |= RAT_MLX90640_FRAME_FIFO_OVERRUN;
    }
    kfifo_in(&dev->frame_fifo, frame, sizeof(*frame));
    spin_unlock_irqrestore(&dev->fifo_lock, irq_flags);

    wake_up_interruptible(&dev->read_queue);
}

static void mlx90640_capture_work(struct work_struct *work)
{
    struct rat_mlx90640_dev *dev =
        container_of(to_delayed_work(work), struct rat_mlx90640_dev, capture_work);
    struct rat_mlx90640_raw_frame frame;
    int ret;

    if (READ_ONCE(dev->stopping))
        return;

    memset(&frame, 0, sizeof(frame));
    mutex_lock(&dev->io_lock);
    ret = mlx90640_capture_frame_locked(dev, &frame);
    mutex_unlock(&dev->io_lock);

    if (!ret) {
        atomic64_inc(&dev->frames_captured);
        mlx90640_fifo_push(dev, &frame);
    } else if (ret != -EAGAIN && ret != -EBADMSG) {
        dev_dbg_ratelimited(&dev->client->dev, "frame capture failed: %d\n", ret);
    }

    schedule_delayed_work(&dev->capture_work,
                          msecs_to_jiffies(mlx90640_poll_period_ms(dev)));
}

static int rat_mlx90640_open(struct inode *inode, struct file *file)
{
    struct miscdevice *miscdev = file->private_data;
    struct rat_mlx90640_dev *dev =
        container_of(miscdev, struct rat_mlx90640_dev, miscdev);

    file->private_data = dev;
    return nonseekable_open(inode, file);
}

static ssize_t rat_mlx90640_read(struct file *file, char __user *buf,
                                size_t count, loff_t *ppos)
{
    struct rat_mlx90640_dev *dev = file->private_data;
    struct rat_mlx90640_raw_frame frame;
    unsigned long irq_flags;
    unsigned int copied;
    int ret;

    if (count < sizeof(frame))
        return -EMSGSIZE;

    if (file->f_flags & O_NONBLOCK) {
        if (kfifo_len(&dev->frame_fifo) < sizeof(frame))
            return -EAGAIN;
    } else {
        ret = wait_event_interruptible(
            dev->read_queue,
            READ_ONCE(dev->stopping) ||
                kfifo_len(&dev->frame_fifo) >= sizeof(frame));
        if (ret)
            return ret;
        if (READ_ONCE(dev->stopping))
            return -ENODEV;
    }

    spin_lock_irqsave(&dev->fifo_lock, irq_flags);
    copied = kfifo_out(&dev->frame_fifo, &frame, sizeof(frame));
    spin_unlock_irqrestore(&dev->fifo_lock, irq_flags);
    if (copied != sizeof(frame))
        return -EIO;

    if (copy_to_user(buf, &frame, sizeof(frame)))
        return -EFAULT;
    return sizeof(frame);
}

static __poll_t rat_mlx90640_poll(struct file *file, poll_table *wait)
{
    struct rat_mlx90640_dev *dev = file->private_data;
    __poll_t mask = 0;

    poll_wait(file, &dev->read_queue, wait);
    if (kfifo_len(&dev->frame_fifo) >= sizeof(struct rat_mlx90640_raw_frame))
        mask |= EPOLLIN | EPOLLRDNORM;
    if (READ_ONCE(dev->stopping))
        mask |= EPOLLHUP;
    return mask;
}

static long rat_mlx90640_ioctl(struct file *file, unsigned int cmd,
                               unsigned long arg)
{
    struct rat_mlx90640_dev *dev = file->private_data;
    struct rat_mlx90640_stats stats;
    unsigned long irq_flags;
    u8 refresh_rate;
    int ret;

    switch (cmd) {
    case RAT_MLX90640_IOC_GET_EEPROM:
        if (copy_to_user((void __user *)arg, &dev->eeprom,
                         sizeof(dev->eeprom)))
            return -EFAULT;
        return 0;

    case RAT_MLX90640_IOC_SET_REFRESH_RATE:
        if (copy_from_user(&refresh_rate, (void __user *)arg,
                           sizeof(refresh_rate)))
            return -EFAULT;
        mutex_lock(&dev->io_lock);
        ret = mlx90640_set_refresh_rate_locked(dev, refresh_rate);
        mutex_unlock(&dev->io_lock);
        return ret;

    case RAT_MLX90640_IOC_GET_STATS:
        memset(&stats, 0, sizeof(stats));
        stats.frames_captured = atomic64_read(&dev->frames_captured);
        stats.frames_dropped = atomic64_read(&dev->frames_dropped);
        stats.i2c_errors = atomic64_read(&dev->i2c_errors);
        stats.integrity_errors = atomic64_read(&dev->integrity_errors);
        stats.last_sequence = READ_ONCE(dev->sequence);
        stats.refresh_rate_code = READ_ONCE(dev->refresh_rate_code);
        stats.fifo_depth = MLX90640_FIFO_DEPTH;
        if (copy_to_user((void __user *)arg, &stats, sizeof(stats)))
            return -EFAULT;
        return 0;

    case RAT_MLX90640_IOC_FLUSH:
        spin_lock_irqsave(&dev->fifo_lock, irq_flags);
        kfifo_reset(&dev->frame_fifo);
        spin_unlock_irqrestore(&dev->fifo_lock, irq_flags);
        return 0;

    default:
        return -ENOTTY;
    }
}

static const struct file_operations rat_mlx90640_fops = {
    .owner = THIS_MODULE,
    .open = rat_mlx90640_open,
    .read = rat_mlx90640_read,
    .poll = rat_mlx90640_poll,
    .unlocked_ioctl = rat_mlx90640_ioctl,
    .compat_ioctl = rat_mlx90640_ioctl,
    .llseek = no_llseek,
};

static int rat_mlx90640_probe_common(struct i2c_client *client)
{
    struct rat_mlx90640_dev *dev;
    u32 refresh_rate = 2;
    int ret;

    if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
        return dev_err_probe(&client->dev, -EOPNOTSUPP,
                             "adapter lacks raw I2C transfer support\n");

    dev = devm_kzalloc(&client->dev, sizeof(*dev), GFP_KERNEL);
    if (!dev)
        return -ENOMEM;

    dev->client = client;
    mutex_init(&dev->io_lock);
    spin_lock_init(&dev->fifo_lock);
    init_waitqueue_head(&dev->read_queue);
    atomic64_set(&dev->frames_captured, 0);
    atomic64_set(&dev->frames_dropped, 0);
    atomic64_set(&dev->i2c_errors, 0);
    atomic64_set(&dev->integrity_errors, 0);
    INIT_DELAYED_WORK(&dev->capture_work, mlx90640_capture_work);

    ret = kfifo_alloc(&dev->frame_fifo,
                      MLX90640_FIFO_DEPTH * sizeof(struct rat_mlx90640_raw_frame),
                      GFP_KERNEL);
    if (ret)
        return ret;

    dev->eeprom.magic = RAT_MLX90640_MAGIC;
    dev->eeprom.version = RAT_MLX90640_ABI_VERSION;
    dev->eeprom.word_count = RAT_MLX90640_EEPROM_WORDS;

    mutex_lock(&dev->io_lock);
    ret = mlx90640_read_words(dev, MLX90640_REG_EEPROM, dev->eeprom.words,
                              RAT_MLX90640_EEPROM_WORDS);
    if (!ret) {
        of_property_read_u32(client->dev.of_node,
                             "melexis,refresh-rate-code", &refresh_rate);
        ret = mlx90640_set_refresh_rate_locked(dev, refresh_rate & 0x07);
    }
    mutex_unlock(&dev->io_lock);
    if (ret)
        goto err_fifo;

    dev->miscdev.minor = MISC_DYNAMIC_MINOR;
    dev->miscdev.name = "mlx90640";
    dev->miscdev.fops = &rat_mlx90640_fops;
    dev->miscdev.parent = &client->dev;
    i2c_set_clientdata(client, dev);

    ret = misc_register(&dev->miscdev);
    if (ret)
        goto err_fifo;

    schedule_delayed_work(&dev->capture_work, 0);
    dev_info(&client->dev,
             "registered /dev/mlx90640, EEPROM=%u words, refresh-code=%u\n",
             dev->eeprom.word_count, dev->refresh_rate_code);
    return 0;

err_fifo:
    kfifo_free(&dev->frame_fifo);
    return ret;
}

#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 3, 0)
static int rat_mlx90640_probe(struct i2c_client *client)
{
    return rat_mlx90640_probe_common(client);
}
#else
static int rat_mlx90640_probe(struct i2c_client *client)
{
    return rat_mlx90640_probe_common(client);
}
#endif

static void rat_mlx90640_remove(struct i2c_client *client)
{
    struct rat_mlx90640_dev *dev = i2c_get_clientdata(client);

    WRITE_ONCE(dev->stopping, true);
    cancel_delayed_work_sync(&dev->capture_work);
    wake_up_interruptible_all(&dev->read_queue);
    misc_deregister(&dev->miscdev);
    kfifo_free(&dev->frame_fifo);
}

static const struct of_device_id rat_mlx90640_of_match[] = {
    { .compatible = "melexis,mlx90640" },
    { }
};
MODULE_DEVICE_TABLE(of, rat_mlx90640_of_match);

static const struct i2c_device_id rat_mlx90640_id[] = {
    { "mlx90640", 0 },
    { }
};
MODULE_DEVICE_TABLE(i2c, rat_mlx90640_id);

static struct i2c_driver rat_mlx90640_driver = {
    .driver = {
        .name = "rat_mlx90640",
        .of_match_table = rat_mlx90640_of_match,
    },
#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 3, 0)
    .probe_new = rat_mlx90640_probe,
#else
    .probe = rat_mlx90640_probe,
#endif
    .remove = rat_mlx90640_remove,
    .id_table = rat_mlx90640_id,
};
module_i2c_driver(rat_mlx90640_driver);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Rat Monitor Project");
MODULE_DESCRIPTION("MLX90640 16-bit register streaming driver with EEPROM and kfifo");
