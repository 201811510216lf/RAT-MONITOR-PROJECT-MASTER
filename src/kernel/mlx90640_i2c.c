#include <linux/i2c.h>
#include <linux/ktime.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/uaccess.h>

#include "rat_monitor_ioctl.h"

struct rat_mlx90640_dev {
    struct i2c_client *client;
    struct miscdevice miscdev;
    struct mutex lock;
    u32 sequence;
};

static int rat_mlx90640_open(struct inode *inode, struct file *file) {
    struct miscdevice *miscdev = file->private_data;
    struct rat_mlx90640_dev *dev = container_of(miscdev, struct rat_mlx90640_dev, miscdev);
    file->private_data = dev;
    return 0;
}

static long rat_mlx90640_ioctl(struct file *file, unsigned int cmd, unsigned long arg) {
    struct rat_mlx90640_dev *dev = file->private_data;
    struct rat_mlx90640_raw_frame frame;
    int i;

    if (cmd != RAT_MLX90640_IOC_GET_FRAME)
        return -ENOTTY;

    memset(&frame, 0, sizeof(frame));
    frame.magic = RAT_MLX90640_MAGIC;
    frame.version = 1;
    frame.word_count = RAT_MLX90640_WORDS;
    frame.timestamp_ns = ktime_get_ns();

    mutex_lock(&dev->lock);
    frame.sequence = ++dev->sequence;
    for (i = 0; i < RAT_MLX90640_WORDS; i++) {
        int ret = i2c_smbus_read_word_data(dev->client, i);
        if (ret < 0) {
            frame.status = ret;
            break;
        }
        frame.words[i] = (u16)ret;
    }
    mutex_unlock(&dev->lock);

    if (copy_to_user((void __user *)arg, &frame, sizeof(frame)))
        return -EFAULT;
    return 0;
}

static const struct file_operations rat_mlx90640_fops = {
    .owner = THIS_MODULE,
    .open = rat_mlx90640_open,
    .unlocked_ioctl = rat_mlx90640_ioctl,
    .compat_ioctl = rat_mlx90640_ioctl,
};

static int rat_mlx90640_probe(struct i2c_client *client) {
    struct rat_mlx90640_dev *dev;
    int ret;

    dev = devm_kzalloc(&client->dev, sizeof(*dev), GFP_KERNEL);
    if (!dev)
        return -ENOMEM;

    dev->client = client;
    mutex_init(&dev->lock);
    dev->miscdev.minor = MISC_DYNAMIC_MINOR;
    dev->miscdev.name = "mlx90640";
    dev->miscdev.fops = &rat_mlx90640_fops;
    i2c_set_clientdata(client, dev);

    ret = misc_register(&dev->miscdev);
    if (ret)
        return ret;

    dev_info(&client->dev, "rat MLX90640 driver registered as /dev/mlx90640\n");
    return 0;
}

static void rat_mlx90640_remove(struct i2c_client *client) {
    struct rat_mlx90640_dev *dev = i2c_get_clientdata(client);
    misc_deregister(&dev->miscdev);
}

static const struct of_device_id rat_mlx90640_of_match[] = {
    {.compatible = "melexis,mlx90640"},
    {}
};
MODULE_DEVICE_TABLE(of, rat_mlx90640_of_match);

static struct i2c_driver rat_mlx90640_driver = {
    .driver = {
        .name = "rat_mlx90640",
        .of_match_table = rat_mlx90640_of_match,
    },
    .probe = rat_mlx90640_probe,
    .remove = rat_mlx90640_remove,
};
module_i2c_driver(rat_mlx90640_driver);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Rat Monitor Project");
MODULE_DESCRIPTION("MLX90640 raw I2C character interface for rat monitor");
