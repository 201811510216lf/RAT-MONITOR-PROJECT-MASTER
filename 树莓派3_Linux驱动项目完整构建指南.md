# 树莓派3 Linux驱动与大鼠温湿度/热成像监测系统构建指南

## 1. 项目目标

本项目以 Raspberry Pi 3B/3B+ 为目标板，在 VMware Workstation Pro 中的 Ubuntu 虚拟机完成交叉编译，最终构建一套包含以下内容的嵌入式 Linux 系统：

- Raspberry Pi 固件引导；
- 可选 U-Boot 二级引导程序；
- 自编译 64 位 Linux 内核；
- 自定义设备树；
- MLX90640 I2C 内核驱动；
- HTU21D 温湿度采集；
- GPIO17 状态 LED；
- 用户态采集守护进程；
- Mosquitto MQTT 服务；
- 电脑或手机实时监测界面；
- 树莓派本机核心体温预测模型；
- 树莓派本机采集、训练、分析、部署全流程。

最终软件分层如下：

```text
Raspberry Pi EEPROM/Boot ROM
             |
Raspberry Pi GPU firmware（start.elf）
             |
      Linux Kernel 或可选 U-Boot
             |
Linux Kernel + Device Tree
             |
+------------+-------------+----------------+
| MLX90640   | HTU21D/IIO  | gpio-leds      |
| I2C驱动    | 温湿度接口  | GPIO17状态灯   |
+------------+-------------+----------------+
             |
       用户态采集守护进程
             |
    特征提取/模型训练/实时预测/本地存储
             |
        Mosquitto MQTT
             |
        电脑或手机网页
```

本手册最终目标不是只做一个“驱动演示”，而是做成论文中那类完整可用系统：树莓派通过 MLX90640 采集体表热成像矩阵，通过 HTU21D 采集环境温湿度，在树莓派本机完成特征提取、模型训练或加载、核心体温预测，并通过 MQTT + WebSocket 让电脑和手机实时查看热图、环境参数、预测体温和采集状态。

## 2. 本文采用的默认条件

本文先按以下条件编写：

- 开发板：Raspberry Pi 3B 或 3B+；
- CPU架构：AArch64/ARM64；
- 虚拟机：Ubuntu 22.04或24.04，建议不少于4核CPU、8 GB内存和60 GB磁盘；
- MLX90640地址：`0x33`；
- MLX90640总线：硬件I2C-1；
- HTU21D地址：`0x40`；
- HTU21D总线：GPIO4/GPIO5模拟的I2C-3；
- LED：GPIO17；
- 网络：无网线场景，树莓派必须通过 WiFi 首启自动联网；
- 默认 WiFi：SSID 为 `XM9`，密码为 `88888888`；
- 调试：建议准备3.3 V USB转TTL串口模块。

如果开发板是 Raspberry Pi 3A+、Compute Module 3，或者必须构建32位系统，需要更换Buildroot配置和设备树，不能直接照搬本文的板级配置。

## 3. 硬件连接

### 3.1 MLX90640

| MLX90640 | Raspberry Pi 3 | 物理引脚 |
|---|---|---:|
| VCC | 3.3 V | 1 |
| GND | GND | 6 |
| SDA | GPIO2/SDA1 | 3 |
| SCL | GPIO3/SCL1 | 5 |

### 3.2 HTU21D

| HTU21D | Raspberry Pi 3 | 物理引脚 |
|---|---|---:|
| VCC | 3.3 V | 17 |
| GND | GND | 20 |
| SDA | GPIO4 | 7 |
| SCL | GPIO5 | 29 |

MLX90640需要较高的I2C传输速率，而HTU21D通常工作在较低速率，因此将两者分到不同总线可以避免整条总线被迫降低速度。

### 3.3 状态LED

```text
GPIO17（物理引脚11）--- 220Ω电阻 --- LED正极
LED负极 ---------------------------- GND
```

### 3.4 串口调试

| USB-TTL | Raspberry Pi 3 |
|---|---|
| GND | GND |
| TTL RX | GPIO14/TXD，物理引脚8 |
| TTL TX | GPIO15/RXD，物理引脚10 |

只能使用3.3 V TTL。不要将5 V串口电平接入树莓派GPIO，也不要连接USB-TTL的5 V供电脚。

串口参数：

```text
115200 baud, 8 data bits, no parity, 1 stop bit
```

## 4. 无网线条件下的总体路线

你现在手头没有网线，因此本项目不能再按“有线网络优先”的方式推进。正确路线是：

```text
先让树莓派3开机自动连接 WiFi
        |
通过 SSH 远程登录
        |
验证 I2C、GPIO、MLX90640、HTU21D
        |
再进入 Buildroot、设备树、驱动，可选进入 U-Boot
```

本手册默认 WiFi 信息如下：

```text
SSID: XM9
Password: 88888888
Country: CN
```

如果你所在地区不是中国大陆，`country=CN`应改为实际地区码，例如美国使用`US`。

Raspberry Pi 3 的板载 WiFi 主要使用 2.4 GHz。因此路由器或手机热点中的`XM9`必须开启 2.4 GHz 频段。如果`XM9`只有 5 GHz，树莓派3可能搜不到。

建议先用 Raspberry Pi OS Lite 完成硬件验证，再用 Buildroot 重做正式驱动项目。这样做的好处是：先排除接线、传感器、电源和 WiFi 问题，后面写驱动时不会把硬件问题误判成驱动问题。

## 5. 快速验证阶段：先用 Raspberry Pi OS Lite 跑通硬件

这一阶段不是最终项目，只是为了确认：

- 树莓派3能通过 WiFi 联网；
- 电脑能 SSH 登录树莓派；
- I2C 能扫描到 MLX90640 和 HTU21D；
- GPIO17 LED 能正常控制；
- MQTT 能在 WiFi 下发布和订阅数据。

### 5.1 烧录 Raspberry Pi OS Lite

在电脑上打开 Raspberry Pi Imager，选择：

```text
Raspberry Pi OS Lite 64-bit
```

进入高级设置，建议填写：

```text
Hostname: rat-monitor
Username: pi
Password: 自己设置
Enable SSH: Yes
WiFi SSID: XM9
WiFi Password: 88888888
WiFi Country: CN
```

烧录完成后，将 SD 卡插入树莓派3，上电等待 1 到 3 分钟。

### 5.2 查找树莓派 IP 并 SSH 登录

优先在路由器或手机热点后台查看已连接设备，找到名称类似`rat-monitor`的设备。

如果电脑和树莓派在同一局域网，也可以尝试：

```bash
ping rat-monitor.local
ssh pi@rat-monitor.local
```

如果`.local`不可用，就使用路由器后台显示的 IP：

```bash
ssh pi@192.168.x.x
```

### 5.3 开启 I2C 并扫描设备

登录树莓派后执行：

```bash
sudo raspi-config
```

选择：

```text
Interface Options
  I2C
    Enable
```

重启：

```bash
sudo reboot
```

安装 I2C 工具：

```bash
sudo apt update
sudo apt install -y i2c-tools
```

扫描默认 I2C-1：

```bash
i2cdetect -y 1
```

如果 MLX90640 和 HTU21D 暂时都接在默认 I2C-1 上，正常应看到：

```text
0x33  MLX90640
0x40  HTU21D
```

如果只能看到一个设备，优先检查接线、电源、GND 是否共地、SDA/SCL 是否接反。

### 5.4 快速验证 MQTT

在树莓派上安装 Mosquitto：

```bash
sudo apt install -y mosquitto mosquitto-clients
sudo systemctl enable --now mosquitto
```

打开一个 SSH 窗口订阅：

```bash
mosquitto_sub -h localhost -t "#" -v
```

另一个 SSH 窗口发布：

```bash
mosquitto_pub -h localhost -t "rat/system/status" -m "wifi ok"
```

如果能收到`rat/system/status wifi ok`，说明 WiFi 下的 MQTT 基础链路正常。

### 5.5 快速验证 LED

GPIO17 对应物理引脚 11。可以先用`raspi-gpio`或 Python 验证 LED 能亮灭。这里只要求确认硬件正常，不需要把正式程序写完。

如果 Raspberry Pi OS Lite 阶段已经确认 WiFi、I2C、LED、MQTT 都正常，再继续进入 Buildroot 驱动项目。否则不要急着写驱动。

## 6. 为什么分阶段构建

不要第一次就同时修改U-Boot、内核、设备树、驱动和根文件系统。推荐按以下顺序推进：

1. Raspberry Pi OS Lite 快速验证 WiFi、I2C、LED 和 MQTT；
2. Buildroot 原生方式启动最小 Linux；
3. Buildroot 系统开机自动连接 WiFi，并能通过 SSH 登录；
4. 加入设备树和传感器；
5. 加入 MLX90640 内核模块；
6. 加入 MQTT 和用户态程序；
7. 系统稳定后，可选将 U-Boot 插入启动链。

每个阶段成功后保存一份可启动镜像和Git提交。

### 6.1 根据实际配置问题确定的工程红线

这几条是根据实际配置过程中已经踩到的坑总结出来的，后续必须严格执行：

1. 不修改 Buildroot 官方源码目录  
   不要改 `buildroot/board/raspberrypi3-64/post-build.sh`、`buildroot/board/raspberrypi3-64/post-image.sh` 或任何官方 board 文件。所有自定义内容只放在：

   ```text
   br2-external/
   ```

   如果确实需要 post-build 或 post-image，也必须写在 `br2-external/board/rat-monitor/rpi3/` 下，再通过 Buildroot 配置项引用。

2. U-Boot 不进入主线流程  
   U-Boot 只作为最后的加分项。只要目标是“论文系统完整可用”，主线启动链保持：

   ```text
   Raspberry Pi firmware -> Linux Kernel -> RootFS
   ```

   在 MQTT、Web、模型预测、数据保存、驱动接口都稳定前，不启用 U-Boot。

3. 不在一个镜像里同时试验多个大改动  
   每次只改一类内容：

   ```text
   WiFi
   设备树
   驱动
   MQTT
   模型
   U-Boot
   ```

   改完必须烧卡验收，通过后再进入下一项。

4. Buildroot 配置坏了不要硬修太久  
   如果出现连续多次配置混乱，优先保留：

   ```text
   br2-external/
   dl/
   rat_monitor_rpi3_defconfig
   ```

   然后重新拉取一份干净 Buildroot。重建比在污染的官方源码树里继续缝补更可靠。

5. 先完成 Raspberry Pi OS Lite 展示版  
   树莓派3资源有限，Buildroot 集成 PyTorch/GPyTorch 难度较高。最终可展示系统先用 Raspberry Pi OS Lite 完成；Buildroot 驱动化作为后续增强。

## 7. VMware Ubuntu编译环境

### 7.1 虚拟机设置

建议：

```text
CPU：4核或以上
内存：8 GB或以上
磁盘：60 GB或以上
网络：NAT或桥接
USB：启用USB控制器，便于写SD卡
```

不要把工程放在VMware共享目录中编译。共享目录可能造成符号链接、权限和文件名大小写问题。工程应放在Ubuntu虚拟机自己的ext4文件系统内，例如：

```bash
mkdir -p ~/work/rat-monitor
cd ~/work/rat-monitor
```

### 7.2 安装依赖

```bash
sudo apt update
sudo apt install -y \
  build-essential git wget curl rsync cpio unzip file bc \
  python3 python3-pip python3-setuptools \
  libncurses-dev flex bison libssl-dev libelf-dev \
  device-tree-compiler qemu-user-static \
  dosfstools mtools parted gdisk picocom minicom
```

检查：

```bash
gcc --version
git --version
dtc --version
```

## 8. 获取Buildroot

为了便于复现，应使用稳定分支，并记录实际提交号。以下使用Buildroot长期维护分支作为示例：

```bash
cd ~/work/rat-monitor
git clone --branch 2025.02.x --depth 1 https://gitlab.com/buildroot.org/buildroot.git
cd buildroot
git rev-parse HEAD | tee ../BUILDROOT_COMMIT.txt
```

如果该分支已停止维护，选择Buildroot官方网站当前长期维护分支，并将分支名称和提交号记录到项目文档中。不要长期使用未固定提交的`master`分支。

查看树莓派配置：

```bash
make list-defconfigs | grep -i raspberrypi3
```

正常情况下应看到类似：

```text
raspberrypi3_64_defconfig
```

## 9. 第一阶段：构建可启动且能自动连接 WiFi 的最小Linux

### 9.1 加载默认配置

```bash
cd ~/work/rat-monitor/buildroot
make raspberrypi3_64_defconfig
```

### 9.2 配置系统

```bash
make menuconfig
```

确认或启用以下内容。不同Buildroot版本的菜单文字可能略有变化，应优先按功能名称查找。

```text
Target options
  Target Architecture = AArch64

System configuration
  System hostname = rat-monitor
  Root password = 自己设置一个临时调试密码
  /dev management = Dynamic using devtmpfs + mdev 或 eudev
  Enable root login with password = 调试阶段启用

Target packages
  Networking applications
    openssh
    iproute2
    iw
    wireless tools
    wpa_supplicant
    mosquitto
    mosquitto-clients
  Hardware handling
    i2c-tools
    rpi-firmware
    linux-firmware
  System tools
    util-linux
```

如果Mosquitto或OpenSSH选项不可见，通常是工具链、线程或动态库依赖未满足。查看菜单底部的依赖说明，不要直接修改Buildroot生成的`.config`绕过依赖。

注意：不要启用 `Custom skeleton`。如果误勾了 `Custom skeleton` 但没有填写路径，编译会报：

```text
package/skeleton-custom/skeleton-custom.mk:22: *** No path specified for the custom skeleton
```

修复方法：

```text
make menuconfig
  System configuration
    Custom skeleton = 取消勾选
```

本项目只使用 `Root filesystem overlay directories`，不使用 `Custom skeleton`。

如果 `rpi-firmware` 或 `linux-firmware` 在菜单里找不到，不要卡在这里。不同 Buildroot 版本菜单位置可能变化，先按 `/` 搜索 `firmware`。如果仍找不到，继续编译基础系统，后面通过启动日志检查 WiFi 固件是否真的缺失。

### 9.3 WiFi 固件和内核配置

Raspberry Pi 3 的板载 WiFi 通常需要 Broadcom `brcmfmac` 驱动和对应固件。Buildroot 菜单中应尽量启用：

```text
linux-firmware
  Broadcom BRCM bcm43xx firmware

rpi-firmware
```

内核配置中需要确认以下功能。不同内核版本可能是`y`或`m`，调试阶段建议直接编进内核或确保模块能自动加载：

```text
CONFIG_CFG80211=y
CONFIG_MAC80211=y
CONFIG_RFKILL=y
CONFIG_BRCMUTIL=y
CONFIG_BRCMFMAC=y
CONFIG_BRCMFMAC_SDIO=y
```

如果系统启动后没有`wlan0`，优先检查：

```bash
dmesg | grep -i brcm
dmesg | grep -i firmware
ip link
```

常见原因是缺少`brcmfmac43430-sdio.bin`、`brcmfmac43430-sdio.txt`等固件文件。

`linux-firmware` 包较大，在国内下载可能很慢。如果下载卡在 `linux-firmware-*.tar.xz`，有三种处理方式：

1. 继续等待或用浏览器/下载工具手动下载相同文件，放入 Buildroot 的 `dl/` 目录；
2. 使用国内镜像下载同名 tar 包，再放入 `dl/`；
3. 暂时取消 `linux-firmware`，先把最小系统跑起来，后续只补树莓派3需要的 Broadcom WiFi 固件。

如果选择手动放入 `dl/`，文件名必须和 Buildroot 正在下载的文件名完全一致，例如：

```bash
cp ~/Downloads/linux-firmware-20250211.tar.xz ~/work/rat-monitor/buildroot/dl/
```

然后重新执行：

```bash
make -j"$(nproc)"
```

Buildroot 会复用 `dl/` 中已有文件。

### 9.4 保存项目配置

```bash
make savedefconfig
cp defconfig ../rat_monitor_rpi3_defconfig
```

### 9.5 编译

```bash
make -j"$(nproc)"
```

第一次编译需要下载源码，耗时可能较长。编译成功后检查：

```bash
ls -lh output/images/
```

通常应至少包含：

```text
sdcard.img
Image
rootfs.ext4
bcm2710-rpi-3-b.dtb
```

3B+通常使用`bcm2710-rpi-3-b-plus.dtb`。

## 10. 写入 WiFi 配置和开机联网脚本

Buildroot 正式系统必须做到：SD 卡烧好后插入树莓派3，开机自动连接`XM9`，然后可以 SSH 登录。

建议通过`br2-external/board/rat-monitor/rpi3/rootfs-overlay/`放置配置文件。也可以先在 Buildroot 的`output/target`中临时验证，但最终应固化到 overlay。

如果此时还没有创建外部项目目录，先执行：

```bash
cd ~/work/rat-monitor
mkdir -p br2-external/board/rat-monitor/rpi3/rootfs-overlay/etc/init.d
```

### 10.1 wpa_supplicant 配置

创建文件：

```text
br2-external/board/rat-monitor/rpi3/rootfs-overlay/etc/wpa_supplicant.conf
```

内容：

```conf
country=CN

network={
    ssid="XM9"
    psk="88888888"
}
```

这里故意使用最小配置。实际调试中发现，部分 Buildroot 编译出的 `wpa_supplicant` 如果没有启用控制接口支持，可能无法识别：

```text
ctrl_interface=/var/run/wpa_supplicant
update_config=1
```

因此第一版不要写这两行。等 WiFi 稳定后，如果确实需要运行时修改 WiFi，再重新启用控制接口。

如果以后要把项目上传 GitHub 或 Gitee，不要上传真实 WiFi 密码。可以改成示例文件：

```text
wpa_supplicant.conf.example
```

正式烧录前再复制为：

```text
wpa_supplicant.conf
```

### 10.2 BusyBox init 开机联网脚本

如果 Buildroot 使用默认 BusyBox init，创建：

```text
br2-external/board/rat-monitor/rpi3/rootfs-overlay/etc/init.d/S40wifi
```

内容：

```sh
#!/bin/sh

case "$1" in
  start)
    echo "Starting WiFi..."
    rfkill unblock wifi 2>/dev/null || true
    ip link set wlan0 up
    killall wpa_supplicant 2>/dev/null || true
    wpa_supplicant -B -i wlan0 -c /etc/wpa_supplicant.conf
    sleep 8
    udhcpc -i wlan0 -q -n -t 5 || udhcpc -i wlan0 -b
    ;;
  stop)
    killall udhcpc 2>/dev/null || true
    killall wpa_supplicant 2>/dev/null || true
    ;;
  restart)
    "$0" stop
    "$0" start
    ;;
esac

exit 0
```

说明：

- `sleep 8` 是为了等待 WiFi 关联完成，再执行 DHCP；
- `udhcpc -q -n -t 5` 表示尝试 5 次，失败就退出；
- 如果 DHCP 暂时失败，再用 `udhcpc -b` 转入后台，避免启动流程被卡死；
- 不要让 `udhcpc` 在前台无限等待，否则树莓派可能看起来像“卡住了”。

确保脚本有执行权限：

```bash
chmod +x br2-external/board/rat-monitor/rpi3/rootfs-overlay/etc/init.d/S40wifi
```

### 10.3 让 Buildroot 使用 rootfs-overlay 并重新打包镜像

回到 Buildroot：

```bash
cd ~/work/rat-monitor/buildroot
make menuconfig
```

设置：

```text
System configuration
  Root filesystem overlay directories = ../br2-external/board/rat-monitor/rpi3/rootfs-overlay
```

保存后重新编译。因为只是加入配置文件和启动脚本，通常不会像第一次完整编译那么久：

```bash
make -j"$(nproc)"
```

编译完成后，确认目标根文件系统中已经包含 WiFi 配置：

```bash
ls output/target/etc/wpa_supplicant.conf
ls output/target/etc/init.d/S40wifi
```

如果这两个文件不存在，说明 overlay 路径没有配置成功，不能继续烧卡。

### 10.4 SSH 登录方式

Buildroot 调试阶段建议启用 root 密码登录，方便没有网线时远程操作。正式展示或长期使用时应改为密钥登录。

开机后在路由器后台查找设备：

```text
rat-monitor
```

然后登录：

```bash
ssh root@rat-monitor.local
```

如果`.local`不可用，使用路由器后台显示的 IP：

```bash
ssh root@192.168.x.x
```

## 11. 烧写第一版镜像

将SD卡接入Ubuntu虚拟机，先确认设备名：

```bash
lsblk -o NAME,SIZE,MODEL,TRAN,MOUNTPOINTS
```

假设SD卡是`/dev/sdX`。`sdX`必须替换为真实设备，不能写分区号，例如不能写成`/dev/sdX1`。

再次检查：

```bash
sudo fdisk -l /dev/sdX
```

卸载自动挂载的分区：

```bash
sudo umount /dev/sdX1 2>/dev/null || true
sudo umount /dev/sdX2 2>/dev/null || true
```

烧写会覆盖目标设备。只有确认`/dev/sdX`确实是SD卡后才执行：

```bash
sudo dd if=output/images/sdcard.img of=/dev/sdX bs=4M status=progress conv=fsync
sync
```

将SD卡插入树莓派，上电。因为你没有网线，应优先观察路由器或手机热点后台，确认`rat-monitor`是否加入 WiFi。若准备了 USB-TTL 串口，也可以同时看启动日志。

## 12. 第一阶段验收

登录后执行：

```bash
uname -a
cat /proc/cpuinfo | head
cat /proc/device-tree/model
ip addr
iw dev
iw dev wlan0 link
cat /etc/wpa_supplicant.conf
mount
```

验收标准：

- 串口能看到完整启动日志；
- 能登录Shell；
- `uname -m`显示`aarch64`；
- 根文件系统正常挂载；
- `ip addr show wlan0`能看到 IP；
- `iw dev wlan0 link`显示已连接到`XM9`；
- PC 可以通过 WiFi `ping`树莓派；
- SSH 能够登录；
- `mosquitto_pub`和`mosquitto_sub`本机测试通过。

如果这一阶段没有通过，不要继续写驱动。

## 13. 完善Buildroot外部项目目录

不要把自定义驱动和应用散落在Buildroot源码中。前面为了 WiFi 已经创建了`rootfs-overlay`目录，这里继续补全完整外部树：

```text
rat-monitor/
├── buildroot/
├── br2-external/
│   ├── external.desc
│   ├── external.mk
│   ├── Config.in
│   ├── board/rat-monitor/rpi3/
│   │   ├── rootfs-overlay/
│   │   ├── overlays/
│   │   ├── post-build.sh
│   │   └── post-image.sh
│   └── package/
│       ├── mlx90640-driver/
│       └── rat-monitor-daemon/
├── docs/
├── BUILDROOT_COMMIT.txt
└── rat_monitor_rpi3_defconfig
```

创建入口文件：

```bash
cd ~/work/rat-monitor
mkdir -p br2-external/board/rat-monitor/rpi3/rootfs-overlay
mkdir -p br2-external/board/rat-monitor/rpi3/overlays
mkdir -p br2-external/package/mlx90640-driver
mkdir -p br2-external/package/rat-monitor-daemon
```

`br2-external/external.desc`：

```text
name: RAT_MONITOR
desc: Raspberry Pi 3 rat thermal monitoring system
```

`br2-external/external.mk`：

```make
include $(sort $(wildcard $(BR2_EXTERNAL_RAT_MONITOR_PATH)/package/*/*.mk))
```

`br2-external/Config.in`：

```make
menu "Rat monitor packages"
source "$BR2_EXTERNAL_RAT_MONITOR_PATH/package/mlx90640-driver/Config.in"
source "$BR2_EXTERNAL_RAT_MONITOR_PATH/package/rat-monitor-daemon/Config.in"
endmenu
```

必须同时创建两个占位 `Config.in`，否则执行 `make BR2_EXTERNAL=../br2-external ...` 时会报：

```text
can't open file ".../package/mlx90640-driver/Config.in"
```

`br2-external/package/mlx90640-driver/Config.in`：

```make
config BR2_PACKAGE_MLX90640_DRIVER
    bool "mlx90640 kernel driver"
    help
      Placeholder for MLX90640 kernel driver package.
```

`br2-external/package/rat-monitor-daemon/Config.in`：

```make
config BR2_PACKAGE_RAT_MONITOR_DAEMON
    bool "rat monitor userspace daemon"
    help
      Placeholder for rat monitor userspace daemon package.
```

这两个只是占位配置，目的是让外部树先能被 Buildroot 正常加载。真正的 `.mk` 和源码可以等驱动阶段再补。

以后使用外部树构建：

```bash
cd ~/work/rat-monitor/buildroot
make BR2_EXTERNAL=../br2-external raspberrypi3_64_defconfig
make BR2_EXTERNAL=../br2-external menuconfig
make BR2_EXTERNAL=../br2-external -j"$(nproc)"
```

如果菜单里没有看到 `Rat monitor packages`，先确认命令中带了：

```bash
BR2_EXTERNAL=../br2-external
```

再确认：

```bash
ls ../br2-external/external.desc
ls ../br2-external/Config.in
ls ../br2-external/package/mlx90640-driver/Config.in
ls ../br2-external/package/rat-monitor-daemon/Config.in
```

## 14. 第二阶段：设备树

### 14.1 设备树Overlay

在`br2-external/board/rat-monitor/rpi3/overlays/rat-monitor-overlay.dts`创建：

```dts
/dts-v1/;
/plugin/;

#include <dt-bindings/gpio/gpio.h>

/ {
    compatible = "brcm,bcm2710";

    fragment@0 {
        target = <&i2c1>;
        __overlay__ {
            status = "okay";
            clock-frequency = <800000>;

            mlx90640: thermal-camera@33 {
                compatible = "melexis,mlx90640";
                reg = <0x33>;
                status = "okay";
            };
        };
    };

    fragment@1 {
        target-path = "/";
        __overlay__ {
            i2c3: i2c-gpio-3 {
                compatible = "i2c-gpio";
                sda-gpios = <&gpio 4 (GPIO_ACTIVE_HIGH | GPIO_OPEN_DRAIN)>;
                scl-gpios = <&gpio 5 (GPIO_ACTIVE_HIGH | GPIO_OPEN_DRAIN)>;
                i2c-gpio,delay-us = <5>;
                #address-cells = <1>;
                #size-cells = <0>;
                status = "okay";

                htu21d@40 {
                    compatible = "meas,htu21";
                    reg = <0x40>;
                    status = "okay";
                };
            };
        };
    };

    fragment@2 {
        target-path = "/";
        __overlay__ {
            leds {
                compatible = "gpio-leds";

                acquisition-led {
                    label = "rat-monitor:acquisition";
                    gpios = <&gpio 17 GPIO_ACTIVE_HIGH>;
                    default-state = "off";
                };
            };
        };
    };
};
```

说明：

- 这是树莓派3的Overlay示例；
- 最终必须以实际内核源码中的GPIO控制器标签和DTS为准；
- 如果`meas,htu21`与目标内核驱动匹配失败，应查看目标内核源码中的HTU21绑定文件和`of_match_table`，不能靠猜测修改；
- 设备树中的`compatible`必须与驱动中的匹配表完全一致。

### 14.2 编译Overlay

```bash
dtc -@ -I dts -O dtb \
  -o rat-monitor.dtbo \
  br2-external/board/rat-monitor/rpi3/overlays/rat-monitor-overlay.dts
```

如果`dt-bindings`头文件找不到，使用内核构建系统编译Overlay，或向`dtc`添加目标内核的include路径。不要删除GPIO标志来掩盖错误。

### 14.3 安装Overlay

第一版先手工安装并验收，不要一上来写自动化脚本。将`rat-monitor.dtbo`复制到SD卡启动分区的`overlays/`目录，并在`config.txt`加入：

```text
arm_64bit=1
enable_uart=1
dtparam=i2c_arm=on
dtoverlay=rat-monitor
```

验收通过后，再考虑自动化。自动化时也不能修改：

```text
buildroot/board/raspberrypi3-64/post-build.sh
buildroot/board/raspberrypi3-64/post-image.sh
```

正确做法是把脚本放在：

```text
br2-external/board/rat-monitor/rpi3/post-build.sh
br2-external/board/rat-monitor/rpi3/post-image.sh
```

然后通过 Buildroot 配置项引用这些脚本。主线阶段建议只使用 `rootfs-overlay`，设备树 Overlay 先手工复制，避免因为镜像打包脚本错误导致 `sdcard.img` 生成失败。

如果确实要自动化复制 `.dtbo`，只能在确认手工方式稳定后再做，并且先保存一份可启动镜像。

### 14.4 内核配置

```bash
make BR2_EXTERNAL=../br2-external linux-menuconfig
```

启用：

```text
Device Drivers
  I2C support
    I2C support
    I2C device interface
    GPIO-based bitbanging I2C
  Industrial I/O support
    Humidity sensors
    Temperature sensors
  LED Support
    LED Class Support
    LED Support for GPIO connected LEDs
  GPIO Support
  Device Tree and Open Firmware support
```

将内核配置保存到固定文件：

```bash
make BR2_EXTERNAL=../br2-external linux-update-defconfig
```

## 15. 设备树验收

启动后执行：

```bash
dmesg | grep -Ei 'i2c|htu|led|mlx'
ls -l /dev/i2c-*
i2cdetect -y 1
i2cdetect -y 3
ls -l /sys/class/leds/
```

预期：

```text
/dev/i2c-1存在
/dev/i2c-3存在
i2c-1地址0x33可见
i2c-3地址0x40可见
/sys/class/leds/rat-monitor:acquisition存在
```

测试LED：

```bash
echo 1 > /sys/class/leds/rat-monitor:acquisition/brightness
sleep 1
echo 0 > /sys/class/leds/rat-monitor:acquisition/brightness
```

注意：设备被内核驱动绑定后，`i2cdetect`可能显示`UU`，表示地址已由驱动占用，这不是故障。

## 16. 第三阶段：MLX90640内核驱动

### 16.1 驱动边界

MLX90640驱动负责：

- I2C设备匹配；
- EEPROM和寄存器读写；
- 刷新率配置；
- 原始帧采集；
- 帧完整性检查；
- 错误重试；
- 帧序号和时间戳；
- 向用户态提供阻塞读取和`poll()`接口；
- 暴露设备状态和配置属性。

驱动不负责：

- MQTT；
- JSON；
- CSV文件；
- GPR/PyTorch推理；
- 网页服务；
- 浮点温度特征计算。

Linux内核代码不应执行PyTorch，也不应直接使用浮点运算。建议驱动输出原始帧和校准区数据，用户态库完成摄氏温度换算。

### 16.2 当前项目实现的寄存器协议

MLX90640不是8位SMBus command设备，必须使用raw I2C传输：先发送2字节大端寄存器地址，再连续读取2N字节数据。当前驱动不再使用`i2c_smbus_read_word_data()`。

驱动使用的关键地址：

```text
0x2400  EEPROM起始地址，连续读取832 words
0x0400  RAM帧起始地址，连续读取832 words
0x8000  状态寄存器，bit3=data ready，bit0=subpage
0x800D  控制寄存器，bits 9:7=刷新率代码
```

单次I2C传输最多读取32 words，长区域分块连续读取。每次传输失败最多重试3次，并在驱动统计中累计I2C错误。

一帧提供给Melexis校准API的834 words定义为：

```text
words[0..831]  从0x0400读取的RAM
words[832]     控制寄存器0x800D
words[833]     状态寄存器bit0对应的subpage
```

### 16.3 `/dev/mlx90640` UAPI

驱动使用`miscdevice`形成：

```text
/dev/mlx90640
```

公共头文件：

```text
include/rat_monitor_ioctl.h
```

核心帧协议：

```c
struct rat_mlx90640_raw_frame {
    uint32_t magic;
    uint32_t version;
    uint32_t sequence;
    uint32_t word_count;
    uint64_t timestamp_ns;
    int32_t status;
    uint16_t status_register;
    uint16_t control_register;
    uint16_t subpage;
    uint16_t flags;
    uint16_t words[834];
};
```

`read()`每次返回一个完整固定长度帧；缓冲区太小返回`EMSGSIZE`。非阻塞读取无帧时返回`EAGAIN`。

ioctl：

```text
RAT_MLX90640_IOC_GET_EEPROM       获取缓存的832-word EEPROM
RAT_MLX90640_IOC_SET_REFRESH_RATE 设置刷新率代码0..7
RAT_MLX90640_IOC_GET_STATS        获取采集/丢帧/I2C/完整性错误统计
RAT_MLX90640_IOC_FLUSH            清空kfifo
```

### 16.4 驱动源码结构

```text
RAT-MONITOR-PROJECT-MASTER/
├── include/rat_monitor_ioctl.h
├── src/kernel/
│   ├── mlx90640_i2c.c
│   ├── Makefile
│   └── README.md
├── lib/rat_mlx90640_read.c
└── src/buildroot/br2-external-rat-monitor/
    └── package/mlx90640-driver/
        ├── Config.in
        └── mlx90640-driver.mk
```

驱动实现链路：

```text
delayed_work
  -> 读取0x8000 data-ready
  -> 清状态
  -> 连续读取0x0400的832 words
  -> 读取0x800D和subpage
  -> 基本完整性检查
  -> 写入16帧kfifo
  -> wake_up_interruptible()
  -> 用户态poll()/read()
```

I2C操作可以休眠，所以采集发生在延迟工作队列中，不在硬中断或高分辨率定时器回调中执行。

### 16.5 编译与安装

在树莓派内核头文件已安装的环境中：

```bash
cd RAT-MONITOR-PROJECT-MASTER/src/kernel
make
sudo insmod mlx90640_i2c.ko
```

检查：

```bash
dmesg | tail -n 50
ls -l /dev/mlx90640
readlink /sys/bus/i2c/devices/1-0033/driver
```

Buildroot中启用：

```text
Target packages
  Rat monitor packages
    mlx90640 kernel driver
```

### 16.6 用户态原始帧验证

项目提供真实的`poll()+read()+ioctl()`测试程序：

```bash
cd RAT-MONITOR-PROJECT-MASTER/lib
cc -I../include rat_mlx90640_read.c -o rat_mlx90640_read
sudo ./rat_mlx90640_read /dev/mlx90640
```

输出必须包含：

- EEPROM magic、版本和832-word长度；
- frame sequence；
- subpage 0/1；
- 状态寄存器和控制寄存器；
- captured、dropped、i2c_errors、integrity_errors统计。

### 16.7 温度校准边界

驱动输出的是原始RAM和EEPROM，不是摄氏温度。项目通过Melexis官方Apache-2.0校准API在用户态完成：

```text
EEPROM -> MLX90640_ExtractParameters()
834-word frame -> MLX90640_GetTa()
834-word frame -> MLX90640_CalculateTo()
坏点/异常点 -> MLX90640_BadPixelsCorrection()
两个subpage合并 -> 24x32摄氏温度矩阵
```

准备官方库并编译桥接库：

```bash
cd RAT-MONITOR-PROJECT-MASTER
./scripts/fetch_melexis_library.sh
make -C src/native
```

生成：

```text
src/native/build/libmlx90640_calibration.so
```

如果GitHub暂时无法访问，不能退回到伪造温度公式；应在可联网电脑下载`melexis/mlx90640-library`后复制到`vendor/melexis-mlx90640/`。

### 16.8 驱动稳定性验证

使用小型C程序连续读取1000帧，统计：

- 成功帧数；
- 丢帧数；
- I2C错误次数；
- 帧间隔；
- CPU占用；
- 运行1小时后是否出现死锁或内存增长。

## 17. 第四阶段：用户态完整系统

前面的 Buildroot、设备树、驱动、U-Boot 是底层工程基础；从本节开始，要把项目做成论文中那样完整可用的系统。

系统目标如下：

```text
MLX90640热矩阵采集
        |
HTU21D环境温湿度采集
        |
坏点修复、边界帧过滤、动态阈值分割
        |
12维热学特征提取
        |
本地保存原始帧、特征表、实验标签
        |
树莓派本机训练或加载模型
        |
实时预测核心体温
        |
MQTT发布
        |
手机/电脑Web实时查看
        |
离线统计分析和论文图表
```

本项目不建议把模型训练、MQTT、Web、CSV、JSON 放进内核。内核负责稳定访问硬件，用户态负责数据、模型和业务逻辑。这种分层既符合 Linux 工程习惯，也能完整复现论文系统。

### 17.1 当前真实用户态项目

当前项目已经完成应用层重构：

```text
RAT-MONITOR-PROJECT-MASTER/
├── src/app/rat_monitor/
│   ├── daemon.py
│   ├── config.py
│   ├── features.py
│   ├── mqtt_bus.py
│   ├── storage.py
│   ├── sensors/
│   │   ├── mlx90640.py
│   │   └── htu21d.py
│   ├── model/gp_model.py
│   ├── training/train_gpr.py
│   └── analysis/
├── src/native/
│   ├── mlx90640_calibration_bridge.c
│   └── Makefile
├── src/web/index.html
└── src/app/models/current/
    ├── train_all.csv
    └── final_model.pth
```

生产数据链不再调用Adafruit Blinka：

```text
/dev/mlx90640 poll/read/ioctl
  -> Python解析固定UAPI
  -> ioctl读取EEPROM
  -> Melexis官方校准API
  -> 24x32摄氏温度矩阵
  -> 论文特征
  -> GPR预测
  -> MQTT/Web
```

`--simulate`模式仍可在无硬件电脑上测试MQTT和特征流程，但生产模式必须存在`/dev/mlx90640`和校准共享库。

### 17.2 论文算法与现有代码的差距

论文热成像部分要求：

- MLX90640 每 5 秒采集一次体表热矩阵；
- HTU21D 同步采集环境温度；
- 植入式体温传感器每 4 秒记录核心体温标签；
- 以植入式体温时间戳为基准，使用 `±7 s` 时间窗对齐；
- 最高温点落入外围 2 像素边界时丢弃该帧；
- 动态阈值为 `tau = Tenv + 4`；
- 提取 12 维特征；
- 使用 RQ-GPR 回归模型预测核心体温；
- 论文结果中总样本量为 19347，RQ-GPR 的 `R2 = 0.8766`，`RMSE = 0.1552`，`MAE = 0.1974`。

现有代码中需要优化的地方：

| 项目 | 旧版问题 | 当前项目状态 |
|---|---|---|---|
| I2C读取 | SMBus 8位command无法表达16位地址 | 内核raw `i2c_transfer()`发送16位地址并分块连续读 |
| Python传感器 | Adafruit Blinka绕过自定义驱动 | 默认`/dev/mlx90640`，使用`poll/read/ioctl` |
| 温度校准 | 驱动原始数据未进入校准算法 | 接入Melexis官方`ExtractParameters/CalculateTo` |
| 温度阈值 | 固定 `24.0` | 已改为 `Tenv + 4` |
| 模型输入 | 旧模型10维 | 兼容旧10维；论文12维需重新训练 |
| 湿度 | 主程序未发布 | 已采集并发布 `relativeHumidity` |
| 边界帧过滤 | 未实现 | 已实现外围2像素无效帧判断 |
| 数据闭环 | 主要加载已有模型 | 已提供训练集构建、训练和评估脚本 |

### 17.3 完整用户态目录设计

建议把最终应用层整理为：

```text
/home/yanglab/Mlx90640Data/
├── app/
│   ├── rat_monitor_daemon.py
│   ├── sensors/
│   │   ├── mlx90640_reader.py
│   │   └── htu21d_reader.py
│   ├── features/
│   │   └── thermal_features.py
│   ├── model/
│   │   ├── gp_model.py
│   │   ├── train_gpr.py
│   │   ├── predict_gpr.py
│   │   ├── evaluate_model.py
│   │   └── artifacts/
│   │       ├── final_model.pth
│   │       ├── scaler_X.pkl
│   │       ├── scaler_y.pkl
│   │       └── model_meta.json
│   ├── analysis/
│   │   ├── align_implant_temperature.py
│   │   ├── build_training_table.py
│   │   └── plot_temperature_result.py
│   └── web/
│       └── index.html
├── data/
│   ├── raw_frames/
│   ├── features/
│   ├── implant_labels/
│   ├── train/
│   └── reports/
└── logs/
```

旧目录只作为历史对照，不再作为生产运行入口。正式入口是安装后的`rat-monitor`命令。

### 17.4 12维特征定义

论文表 3.1 的 12 维特征应固定为模型协议，不要随意改顺序。

```text
f1  averageOutTemperThan      高温区均值 mean(S_high)
f2  averageOutTemperLow       低温区均值 mean(S_low)
f3  medianOutTemperThan       高温区中位数 median(S_high)
f4  medianOutTemperAll        全局中位数 median(T)
f5  outTemperMax              全局最高温 max(T)
f6  stdAll                    全局标准差 std(T)
f7  stdThan                   高温区标准差 std(S_high)
f8  distance                  最高温点到视场中心的欧氏距离
f9  numOutTemperThan          高温区像素数量
f10 numOutTemperLow           低温区像素数量
f11 averageAll                全局平均温度 mean(T)
f12 environmentTemperature    HTU21D环境温度 Tenv
```

训练 CSV 的字段建议固定为：

```text
inTime,inTemper,
averageOutTemperThan,averageOutTemperLow,
medianOutTemperThan,medianOutTemperAll,
outTemperMax,stdAll,stdThan,distance,
numOutTemperThan,numOutTemperLow,
averageAll,environmentTemperature,
relativeHumidity
```

其中：

- `inTime`：植入式体温传感器时间戳；
- `inTemper`：核心体温真实标签；
- `relativeHumidity`：可作为扩展特征，若训练模型不用，也应保存用于环境分析。

### 17.5 边界帧过滤规则

MLX90640 矩阵在 Python 中通常为：

```text
24行 × 32列
```

论文中最高温点不能落入外围 2 像素。对 `temperature[row, col]` 可写成：

```text
2 <= row < 22
2 <= col < 30
```

如果不满足：

- 原始帧可以保存到 `raw_frames/invalid/`；
- 特征表中标记 `valid_frame = 0`；
- 不参与训练；
- 实时预测时发布状态 `frame_valid=false`，网页显示“动物疑似在边缘或视场异常”。

### 17.6 动态阈值分割

论文要求：

```text
tau = Tenv + 4
```

其中 `Tenv` 来自 HTU21D 环境温度。高温区和低温区定义：

```text
S_high = T[T > tau]
S_low  = T[T <= tau]
```

现有主程序中的：

```python
stats = calculate_temperature_statistics(temperature, threshold=24.0)
```

应改为：

```python
threshold = environment_temperature + 4.0
stats = calculate_temperature_statistics(temperature, threshold=threshold)
```

### 17.7 树莓派3上模型策略

你要求模型和预测都在树莓派上完成，因此本项目采用“两级模型策略”：

第一阶段，论文复现优先：

```text
Raspberry Pi OS Lite 64-bit
Python venv
torch + gpytorch + pandas + numpy
加载 final_model.pth
树莓派本机实时预测
```

第二阶段，嵌入式系统优化：

```text
Buildroot
驱动 + C/Python轻量用户态
如果PyTorch/GPyTorch集成困难，则保留 Raspberry Pi OS Lite 展示版
Buildroot版完成驱动、采集、MQTT和轻量模型接口
```

原因是 Raspberry Pi 3 内存和性能有限，完整 PyTorch + GPyTorch 在 Buildroot 中编译和运行成本较高。为了保证最终系统“像论文一样可用”，必须先用 Raspberry Pi OS Lite 完成可运行版本；Buildroot/U-Boot/驱动作为工程增强版逐步替换底层。

这不是降低要求，而是把项目分成可交付系统和底层深化两条线：

```text
论文完整系统线：采集 -> 训练 -> 预测 -> MQTT/Web -> 分析
Linux驱动工程线：U-Boot -> Kernel -> Device Tree -> Driver -> RootFS
```

最终答辩或简历可以说：系统已实现论文完整功能，同时完成驱动化改造方案和关键底层模块。

## 18. Mosquitto配置

根文件系统Overlay中创建：

```text
/etc/mosquitto/conf.d/rat-monitor.conf
```

调试阶段：

```conf
listener 1883
protocol mqtt
allow_anonymous true

listener 8080
protocol websockets
allow_anonymous true
```

只能在隔离的实验局域网中临时使用匿名模式。正式使用必须：

- 创建用户名和密码；
- 配置ACL；
- 禁止匿名访问；
- 外网访问使用TLS或VPN；
- 不直接把1883和8080端口暴露到互联网。

测试：

```bash
mosquitto_sub -h 127.0.0.1 -t 'rat-monitor/#' -v &
mosquitto_pub -h 127.0.0.1 -t 'rat-monitor/test' -m 'hello'
```

现有代码使用的主题是：

```text
sensor/temperature
sensor/display
sensor/save_control
sensor/save_status
```

为了兼容当前网页，第一版可以继续使用这些主题。后续工程化时再逐步迁移到：

```text
rat-monitor/device01/thermal/frame
rat-monitor/device01/environment
rat-monitor/device01/prediction
rat-monitor/device01/status
rat-monitor/device01/command
```

### 18.1 实时查看数据内容

建议 MQTT 发布分为 4 类，不要把所有数据塞进一个主题：

```text
sensor/temperature      32×24热矩阵，用于热图
sensor/display          环境温度、湿度、预测核心体温、帧状态
sensor/save_status      保存状态
sensor/save_control     前端控制开始/停止保存
```

`sensor/display`建议格式：

```json
{
  "time": "20260624_10_30_00_123",
  "environmentTemperature": 24.2,
  "relativeHumidity": 56.1,
  "threshold": 28.2,
  "predictedTemperature": 37.3,
  "frameValid": true,
  "sequence": 1234
}
```

`sensor/temperature`建议只发布矩阵：

```json
[
  [24.1, 24.2, 24.3],
  [24.0, 31.5, 33.1]
]
```

真实数据应为 24 行、32 列。

### 18.2 手机和电脑查看方式

树莓派开机后，电脑或手机连同一个 WiFi：

```text
XM9
```

浏览器访问：

```text
http://树莓派IP:8000
```

网页通过 WebSocket 连接：

```text
ws://树莓派IP:8080
```

因此 Mosquitto 必须同时打开：

```text
1883  MQTT
8080  WebSocket
```

如果网页显示 MQTT 离线，先在树莓派上测试：

```bash
mosquitto_sub -h 127.0.0.1 -t "#" -v
```

再用电脑测试：

```bash
mosquitto_sub -h 树莓派IP -p 1883 -t "#" -v
```

## 19. Raspberry Pi OS Lite 论文完整系统部署

这一节用于做最终可展示系统。它优先保证功能完整：采集、保存、训练、预测、MQTT、Web 全部在树莓派上完成。

### 19.1 安装系统依赖

树莓派已连接 WiFi 后执行：

```bash
sudo apt update
sudo apt install -y \
  python3 python3-venv python3-pip \
  i2c-tools git build-essential raspberrypi-kernel-headers \
  mosquitto mosquitto-clients \
  python3-dev libopenblas-dev
```

开启服务：

```bash
sudo systemctl enable --now mosquitto
```

### 19.2 配置 Mosquitto WebSocket

复制或创建：

```bash
sudo nano /etc/mosquitto/conf.d/mlx90640.conf
```

写入：

```conf
listener 1883
protocol mqtt
allow_anonymous true

listener 8080
protocol websockets
allow_anonymous true
```

重启：

```bash
sudo systemctl restart mosquitto
sudo systemctl status mosquitto
```

### 19.3 部署当前真实项目

在树莓派上建立目录：

```bash
sudo mkdir -p /home/yanglab/Mlx90640Data
sudo chown -R $USER:$USER /home/yanglab/Mlx90640Data
```

把 Windows 工作区中的项目复制到树莓派：

```text
C:\热成像\树莓派各版本的代码\RAT-MONITOR-PROJECT-MASTER
```

复制到：

```text
/home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
```

可在Windows中执行：

```powershell
.\scripts\deploy_to_pi.ps1 -PiHost rat-monitor.local -PiUser yanglab
```

### 19.4 编译驱动、设备树和校准库

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
make -C src/kernel
sudo make -C src/kernel install
sudo depmod -a
```

编译设备树Overlay：

```bash
cpp -nostdinc \
  -I/lib/modules/$(uname -r)/build/include \
  -undef -x assembler-with-cpp \
  src/buildroot/br2-external-rat-monitor/board/rat-monitor/rpi3/overlays/rat-monitor-overlay.dts \
  | dtc -@ -I dts -O dtb -o rat-monitor.dtbo

sudo cp rat-monitor.dtbo /boot/firmware/overlays/
```

旧系统启动分区是`/boot`时，将目标目录改为`/boot/overlays/`。

获取并编译Melexis官方用户态校准库：

```bash
./scripts/fetch_melexis_library.sh
make -C src/native
```

如果树莓派无法访问GitHub，在可联网电脑下载官方`melexis/mlx90640-library`，完整复制到：

```text
vendor/melexis-mlx90640/
```

然后只执行`make -C src/native`。

### 19.5 开启 I2C、设备树和驱动

编辑：

```bash
sudo nano /boot/firmware/config.txt
```

或老系统路径：

```bash
sudo nano /boot/config.txt
```

加入：

```text
dtparam=i2c_arm=on
dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5
dtoverlay=rat-monitor
```

重启：

```bash
sudo reboot
```

检查：

```bash
i2cdetect -y 1
i2cdetect -y 3
```

期望：

```text
I2C-1: 0x33或UU  MLX90640；UU表示已被驱动绑定
I2C-3: 0x40  HTU21D
```

检查驱动：

```bash
ls -l /dev/mlx90640
dmesg | grep -i mlx90640
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER/lib
cc -I../include rat_mlx90640_read.c -o rat_mlx90640_read
sudo ./rat_mlx90640_read /dev/mlx90640
```

### 19.6 创建Python环境

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e src/app
```

不再安装`adafruit-blinka`或`adafruit-circuitpython-mlx90640`。生产读取必须通过`/dev/mlx90640`。

### 19.7 手动运行完整系统

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
source .venv/bin/activate
rat-monitor
```

另开一个 SSH 窗口观察 MQTT：

```bash
mosquitto_sub -h 127.0.0.1 -t "#" -v
```

再开网页服务：

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER/src/web
source ../../.venv/bin/activate
python -m http.server 8000
```

电脑或手机访问：

```text
http://树莓派IP:8000
```

能看到热图、环境参数和预测体温后，说明论文系统主体已经跑通。

### 19.8 systemd 开机自启动

项目已经提供：

```text
config/systemd/rat-monitor.service
config/systemd/rat-monitor-web.service
```

启用：

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
sudo cp config/systemd/rat-monitor.service /etc/systemd/system/
sudo cp config/systemd/rat-monitor-web.service /etc/systemd/system/
sudo cp config/udev/99-rat-monitor.rules /etc/udev/rules.d/
sudo usermod -aG i2c,gpio yanglab
sudo udevadm control --reload-rules
sudo udevadm trigger
sudo systemctl daemon-reload
sudo systemctl enable --now rat-monitor.service
sudo systemctl enable --now rat-monitor-web.service
```

检查：

```bash
systemctl status rat-monitor.service
systemctl status rat-monitor-web.service
journalctl -u rat-monitor.service -f
```

## 20. 采集、训练、预测、分析全流程

这一节是项目的科研闭环，也是区别于普通驱动项目的核心。

### 20.1 数据采集模式

系统应支持两种采集：

```text
模式A：实时监测模式
  只显示热图、环境温湿度和预测体温，不保存或少量保存。

模式B：训练数据采集模式
  保存原始热矩阵、环境温湿度、12维特征、植入式核心体温标签。
```

网页点击“开始采集”后，向 MQTT 发布：

```json
{
  "command": "start_save",
  "time": "2026-06-24T10:30:00+08:00"
}
```

点击“停止采集”后发布：

```json
{
  "command": "stop_save",
  "time": "2026-06-24T11:30:00+08:00"
}
```

树莓派收到命令后：

- LED 常亮；
- 保存特征 CSV；
- 保存必要的原始帧；
- MQTT 返回保存状态。

### 20.2 数据文件规范

建议按日期保存：

```text
/home/yanglab/Mlx90640Data/data/
├── raw_frames/20260624/
│   ├── frame_20260624_103000_123.csv
│   └── frame_20260624_103005_123.csv
├── features/
│   └── FeatureData20260624.csv
├── implant_labels/
│   └── ImplantTemperature20260624.csv
├── train/
│   └── train_all.csv
└── reports/
    ├── model_metrics_20260624.json
    └── prediction_curve_20260624.png
```

特征 CSV 至少包含：

```text
Time,
averageOutTemperThan,averageOutTemperLow,
medianOutTemperThan,medianOutTemperAll,
outTemperMax,stdAll,stdThan,distance,
numOutTemperThan,numOutTemperLow,
averageAll,environmentTemperature,relativeHumidity,
threshold,frameValid,predictedTemperature
```

训练 CSV 包含标签：

```text
inTime,inTemper,
averageOutTemperThan,averageOutTemperLow,
medianOutTemperThan,medianOutTemperAll,
outTemperMax,stdAll,stdThan,distance,
numOutTemperThan,numOutTemperLow,
averageAll,environmentTemperature,relativeHumidity
```

### 20.3 与植入式体温标签对齐

论文使用植入式传感器记录真实核心体温，每 4 秒一次；MLX90640 和 HTU21D 每 5 秒一次。对齐规则：

```text
以植入式体温时间戳 inTime 为基准
在 ±7 秒窗口内查找热成像特征
若窗口内存在多帧，取特征均值
若窗口内无有效帧，则丢弃该标签
```

输出：

```text
train_all.csv
```

这个文件就是模型训练入口。

### 20.4 树莓派本机训练模型

进入虚拟环境：

```bash
cd /home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER
source .venv/bin/activate
```

训练脚本：

```text
src/app/rat_monitor/training/train_gpr.py
```

论文12维新数据训练示例：

```bash
python -m rat_monitor.training.train_gpr \
  --csv data/train/train_all_12d.csv \
  --out src/app/models/paper12 \
  --mode 12d_paper
```

训练流程：

```text
读取 train_all.csv
按固定特征顺序取 12 维输入
标准化 X 和 y
构建 RQ-GPR 模型
十折交叉验证
输出 R2、RMSE、MAE
保存 final_model.pth
保存 model_meta.json
```

`model_meta.json`必须记录：

```json
{
  "model_type": "RQ-GPR",
  "feature_columns": [
    "averageOutTemperThan",
    "averageOutTemperLow",
    "medianOutTemperThan",
    "medianOutTemperAll",
    "outTemperMax",
    "stdAll",
    "stdThan",
    "distance",
    "numOutTemperThan",
    "numOutTemperLow",
    "averageAll",
    "environmentTemperature"
  ],
  "label_column": "inTemper",
  "threshold_rule": "tau = environmentTemperature + 4",
  "frame_filter": "max temperature point must not be in outer 2 pixels",
  "train_csv": "train_all.csv"
}
```

注意：现有代码当前模型输入为 10 维。如果继续使用现有`final_model.pth`，就必须继续用原来的 10 维输入；如果要严格贴合论文，应重新训练 12 维模型，并同步修改预测代码。

### 20.5 模型评估

每次训练后生成：

```text
reports/model_metrics.json
reports/prediction_vs_label.csv
reports/prediction_curve.png
```

指标：

```text
R2
RMSE
MAE
```

目标参考论文：

```text
R2 ≈ 0.8766
RMSE ≈ 0.1552
MAE ≈ 0.1974
```

实际树莓派复现实验中，结果可能因数据量、环境、传感器安装高度、动物活动状态不同而变化。手册中应记录每次训练的数据来源和模型版本。

### 20.6 实时预测

实时预测流程：

```text
采集 MLX90640 24×32 矩阵
读取 HTU21D 环境温度和湿度
坏点插值
边界帧检查
tau = Tenv + 4
提取12维特征
加载 final_model.pth
预测核心体温
MQTT发布 sensor/display
网页刷新预测体温
```

如果使用现有 10 维模型，实时预测输入必须保持：

```text
averageOutTemperThan
averageOutTemperLow
medianOutTemperThan
medianOutTemperAll
outTemperMax
stdAll
stdThan
distance
numOutTemperThan
numOutTemperLow
```

如果使用新训练的 12 维模型，实时预测输入改为：

```text
上述10维 + averageAll + environmentTemperature
```

特征顺序必须和训练时完全一致。

### 20.7 离线分析

系统应支持从保存数据生成分析结果：

- SCI 前、中、后三阶段核心体温均值；
- 体温波动幅度；
- 真实核心体温和预测核心体温曲线；
- Control 与 Rehab 分组对比；
- 模型误差随环境温度变化情况；
- 高温区均值、全局中位数、温度离散度等特征变化。

输出目录：

```text
/home/yanglab/Mlx90640Data/data/reports/
```

这些结果用于支撑论文中“热成像反演核心体温”和“自主神经稳态评估”的叙事。

### 20.8 最终完整系统验收

完整系统必须同时满足：

- 树莓派开机自动连接 WiFi；
- Mosquitto 自动启动；
- 采集程序自动启动；
- Web 页面自动可访问；
- MLX90640 热图实时刷新；
- HTU21D 环境温度和湿度实时刷新；
- 树莓派本机输出预测核心体温；
- 手机或电脑可通过 MQTT/Web 实时查看；
- 前端可以开始/停止保存；
- 本地生成特征 CSV；
- 能用采集数据生成训练集；
- 能在树莓派本机训练或至少重新加载模型推理；
- 能输出 R2、RMSE、MAE；
- 断开 MQTT、I2C 异常或 WiFi 抖动时，程序不会直接崩溃。

## 21. systemd与Buildroot init选择

Buildroot默认可能使用BusyBox init。如果需要systemd，应在项目早期确定，避免后期切换导致启动脚本全部重写。

对于本项目：

- 希望系统小、启动简单：使用BusyBox init；
- 希望复用现有`.service`文件、使用journald和依赖管理：选择systemd。

如果采用systemd，采集服务示例：

```ini
[Unit]
Description=Rat thermal monitoring daemon
After=network-online.target mosquitto.service
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/rat-monitor-daemon -c /etc/rat-monitor/config.json
Restart=on-failure
RestartSec=3
User=ratmonitor
Group=ratmonitor
WatchdogSec=30

[Install]
WantedBy=multi-user.target
```

正式版本不应使用root运行MQTT和采集应用。驱动设备权限可以通过udev规则或专用用户组授予。

## 22. 可选增强阶段：加入U-Boot

### 22.1 理解树莓派启动限制

本阶段是可选增强，不是主线必做项。只有满足以下条件后才允许进入：

- Raspberry Pi OS Lite 论文系统已经完整可用；
- MQTT/Web 实时查看正常；
- 树莓派本机预测正常；
- Buildroot 最小系统能稳定启动并连接 WiFi；
- 已经保存至少一份可启动 SD 卡镜像；
- 当前 Buildroot 源码树没有被手工修改官方 `board/` 脚本。

如果只是为了完成一个完整可用系统，可以跳过 U-Boot。U-Boot 的价值是展示启动链理解、启动参数管理和嵌入式工程深度，但它不是温湿度/热成像/MQTT/模型预测功能的必要条件。

树莓派3并不是上电后直接执行U-Boot。实际链路是：

```text
SoC Boot ROM
  → SD卡FAT分区中的树莓派固件
  → 固件加载设备树和U-Boot
  → U-Boot加载Linux Image
  → Linux挂载根文件系统
```

因此，“自己配置U-Boot”指的是将U-Boot作为树莓派固件后的二级引导程序，而不是替换芯片Boot ROM和GPU固件。

重要红线：

- 不要修改 `buildroot/board/raspberrypi3-64/post-build.sh`；
- 不要修改 `buildroot/board/raspberrypi3-64/post-image.sh`；
- 不要在主线可用镜像上直接试 U-Boot；
- 建议复制一份独立实验目录，例如：

```bash
cd ~/work/rat-monitor
cp -a buildroot buildroot-uboot-exp
```

然后只在 `buildroot-uboot-exp` 中实验 U-Boot。

### 22.2 单独编译U-Boot

先查看U-Boot源码中实际存在的树莓派3配置：

```bash
cd ~/work/rat-monitor
git clone https://source.denx.de/u-boot/u-boot.git
cd u-boot
ls configs/rpi_3*defconfig
```

使用源码中实际存在的64位配置，例如：

```bash
make rpi_3_defconfig
make menuconfig
make -j"$(nproc)" CROSS_COMPILE=aarch64-linux-gnu-
```

如果系统没有交叉工具链：

```bash
sudo apt install -y gcc-aarch64-linux-gnu
```

检查产物：

```bash
file u-boot.bin
ls -lh u-boot.bin
```

### 22.3 U-Boot启动脚本

创建`boot.cmd`：

```bash
setenv bootargs 'console=serial0,115200 console=tty1 root=/dev/mmcblk0p2 rootwait rw'
fatload mmc 0:1 ${kernel_addr_r} Image
booti ${kernel_addr_r} - ${fdt_addr}
```

生成脚本：

```bash
mkimage -A arm64 -T script -C none \
  -n 'Rat monitor boot' \
  -d boot.cmd boot.scr
```

`mkimage`由`u-boot-tools`提供：

```bash
sudo apt install -y u-boot-tools
```

### 22.4 FAT启动分区配置

放入：

```text
u-boot.bin
boot.scr
Image
bcm2710-rpi-3-b.dtb
overlays/rat-monitor.dtbo
树莓派官方固件文件
```

`config.txt`关键配置：

```text
arm_64bit=1
enable_uart=1
kernel=u-boot.bin
dtparam=i2c_arm=on
dtoverlay=rat-monitor
```

这里让树莓派固件先加载基础DTB和Overlay，然后把最终设备树传给U-Boot。`boot.scr`使用固件传入的`${fdt_addr}`启动内核，避免重新加载未应用Overlay的基础DTB。

在U-Boot命令行先验证：

```text
printenv fdt_addr
fdt addr ${fdt_addr}
fdt print /leds
fdt print /i2c-gpio-3
i2c dev 1
i2c probe
```

不同U-Boot版本的树莓派环境变量可能不同。如果`${fdt_addr}`为空，应在U-Boot命令行使用`bdinfo`和`printenv`确认固件传入的DTB地址，再修改启动脚本，不能直接写死一个未经验证的内存地址。

### 22.5 U-Boot验收

串口日志必须依次看到：

```text
U-Boot版本信息
DRAM容量
MMC设备
加载Image成功
Starting kernel ...
Linux内核日志
```

在U-Boot倒计时阶段按键，应能进入命令行并执行：

```text
version
bdinfo
mmc list
fatls mmc 0:1
printenv
```

## 23. 自动化构建

项目稳定后，提供统一入口：

```bash
./scripts/build.sh
./scripts/test-image.sh
./scripts/flash.sh /dev/sdX
```

`build.sh`至少完成：

1. 检查Buildroot提交号；
2. 加载项目defconfig；
3. 编译内核、驱动和根文件系统；如处于可选增强阶段，再编译U-Boot；
4. 编译设备树Overlay；
5. 生成SD卡镜像；
6. 输出SHA-256校验值；
7. 保存构建时间和版本信息。

镜像版本文件示例：

```text
/etc/rat-monitor-release
```

内容：

```text
PROJECT_VERSION=0.1.0
BUILDROOT_COMMIT=...
LINUX_VERSION=...
UBOOT_VERSION=...
DRIVER_VERSION=...
BUILD_TIME=...
```

## 24. 完整验收清单

### 24.1 启动层

- 主线镜像中，树莓派固件能够直接加载Linux内核；
- 可选U-Boot镜像中，U-Boot串口可交互；
- 可选U-Boot镜像中，U-Boot能够读取FAT分区；
- 可选U-Boot镜像中，U-Boot能够加载内核并传递设备树；
- 内核能够挂载根文件系统。

### 24.2 驱动层

- `mlx90640_i2c.ko`加载成功；
- `/dev/mlx90640`存在；
- HTU21D温度和湿度可读取；
- LED可由LED class控制；
- I2C断开后驱动不会死锁；
- 传感器恢复连接后能够重新工作或给出明确错误。

### 24.3 用户态

- 守护进程开机启动；
- MQTT断线后自动重连；
- MQTT不可用时采集线程不阻塞；
- 本地数据按日期滚动保存；
- 磁盘空间不足时产生报警；
- LED能够表达启动、采集、错误状态。

### 24.4 论文完整系统层

- Raspberry Pi OS Lite 展示版能够完整运行；
- `rat-monitor`通过`/dev/mlx90640`读取原始帧；
- Python生产依赖中不存在Adafruit Blinka MLX90640包；
- EEPROM能通过ioctl读取并成功执行`MLX90640_ExtractParameters`；
- 两个subpage经过`MLX90640_CalculateTo`形成24×32摄氏温度矩阵；
- HTU21D模块能读取环境温度和湿度；
- `final_model.pth`能在树莓派本机加载；
- 树莓派本机能输出预测核心体温；
- `sensor/temperature`持续发布 24×32 热矩阵；
- `sensor/display`持续发布环境温度、湿度、阈值、预测体温；
- 手机或电脑网页能实时显示热图和预测结果；
- 前端开始/停止采集命令能控制本地 CSV 保存；
- LED 能区分待机闪烁、采集常亮和异常状态。

### 24.5 模型训练与分析层

- 能从原始帧和环境数据生成特征 CSV；
- 能与植入式体温标签按 `±7 s` 时间窗对齐；
- 能生成 `train_all.csv`；
- 能在树莓派本机训练或重新加载 RQ-GPR 模型；
- 能输出 `R2`、`RMSE`、`MAE`；
- 模型文件包含训练数据版本和特征顺序；
- 能生成真实体温与预测体温对比曲线；
- 能对 SCI 前、中、后三阶段体温均值和波动进行分析；
- 现有 10 维模型与论文 12 维模型的差异在文档中说明清楚。

### 24.6 数据质量

- 矩阵始终为24×32；
- 帧序号连续；
- 时间戳单调；
- 环境温湿度与热矩阵时间对齐；
- 实现坏点修复和边界帧过滤；
- 特征顺序与模型训练完全一致；
- 连续运行24小时无崩溃；
- 连续运行期间统计I2C错误和丢帧率。

### 24.7 网络安全

- 正式版本关闭匿名MQTT；
- 使用密码和ACL；
- 外部访问使用TLS或VPN；
- 普通用户不能任意修改系统文件；
- Web服务不以root身份运行。

## 25. 常见故障定位

### 25.0 Buildroot 被改乱后的恢复策略

如果出现以下情况：

- 改过 `buildroot/board/raspberrypi3-64/post-build.sh`；
- 改过 `buildroot/board/raspberrypi3-64/post-image.sh`；
- `genimage.cfg` 找不到；
- `target-post-image` 反复失败；
- 不确定官方 Buildroot 目录是否被污染；
- `git checkout` 报“路径规格未匹配任何 git 已知文件”；

不要继续在这个 Buildroot 目录里缝补。最稳方案是保留外部成果，重建干净 Buildroot。

先备份这些目录和文件：

```bash
cd ~/work/rat-monitor
mkdir -p backup_before_rebuild
cp -a br2-external backup_before_rebuild/
cp -a buildroot/dl backup_before_rebuild/dl 2>/dev/null || true
cp -a rat_monitor_rpi3_defconfig backup_before_rebuild/ 2>/dev/null || true
```

然后重新获取干净 Buildroot：

```bash
cd ~/work/rat-monitor
mv buildroot buildroot_broken_$(date +%Y%m%d_%H%M%S)
git clone --branch 2025.02.x --depth 1 https://gitlab.com/buildroot.org/buildroot.git
cp -a backup_before_rebuild/dl buildroot/dl 2>/dev/null || true
```

重新配置：

```bash
cd ~/work/rat-monitor/buildroot
make BR2_EXTERNAL=../br2-external raspberrypi3_64_defconfig
make BR2_EXTERNAL=../br2-external menuconfig
```

只重新设置必要项：

```text
System hostname
Root password
Enable root login with password
Root filesystem overlay directories
openssh / wpa_supplicant / iw / i2c-tools / mosquitto
```

不要恢复旧的 `buildroot/.config`，因为旧 `.config` 可能包含导致问题的选项，例如 `Custom skeleton`。

### 25.1 树莓派没有任何串口输出

检查：

- TTL是否为3.3 V；
- TX/RX是否交叉连接；
- `enable_uart=1`；
- 串口是否为115200 8N1；
- SD卡FAT分区是否包含完整固件；
- 电源是否稳定。

### 25.2 出现彩虹屏或停在固件阶段

通常检查：

- `start.elf`和`fixup.dat`是否匹配；
- `kernel=`文件名是否存在；
- 如果启用了可选 U-Boot，检查 U-Boot 是否为正确架构；
- `arm_64bit=1`是否设置。

### 25.3 可选 U-Boot 启动但找不到Image

在U-Boot执行：

```text
mmc list
mmc dev 0
part list mmc 0
fatls mmc 0:1
```

确认文件名大小写。Linux文件系统区分大小写，FAT显示行为也可能造成误判。

### 25.4 Buildroot 启动后没有 wlan0 或连不上 XM9

先确认 WiFi 硬件和固件是否加载：

```bash
ip link
dmesg | grep -i brcm
dmesg | grep -i firmware
```

如果没有`wlan0`，通常是内核缺少`CONFIG_BRCMFMAC_SDIO`或根文件系统缺少 Broadcom WiFi 固件。

如果有`wlan0`但连接不上`XM9`，检查：

```bash
cat /etc/wpa_supplicant.conf
iw dev wlan0 scan | grep -A 5 "SSID: XM9"
iw dev wlan0 link
```

重点确认：

- `XM9`是否开启 2.4 GHz；
- 密码是否确实是`88888888`；
- `country=CN`是否符合当前地区；
- `S40wifi`是否有执行权限；
- `wpa_supplicant`和`udhcpc`是否被 Buildroot 打进系统。

手动重连测试：

```bash
killall wpa_supplicant 2>/dev/null || true
ip link set wlan0 up
wpa_supplicant -B -i wlan0 -c /etc/wpa_supplicant.conf
udhcpc -i wlan0
ip addr show wlan0
```

如果 `wpa_supplicant` 报：

```text
unknown global field 'ctrl_interface=/var/run/wpa_supplicant'
Invalid configuration line
```

说明当前 Buildroot 中的 `wpa_supplicant` 配置不支持该控制接口写法。把 `/etc/wpa_supplicant.conf` 改成最小版本：

```conf
country=CN

network={
    ssid="XM9"
    psk="88888888"
}
```

然后重启 WiFi：

```bash
/etc/init.d/S40wifi restart
```

如果 `udhcpc` 一直刷 `sending discover`，说明还没有成功关联到 WiFi。先看：

```bash
iw dev wlan0 link
iw dev wlan0 scan | grep -A 5 "SSID: XM9"
```

能扫到 `XM9` 但连不上，多半是密码、2.4 GHz、国家码或信号问题；扫不到 `XM9`，优先确认热点是否开启 2.4 GHz。

### 25.5 Buildroot 报 Custom skeleton 没有路径

错误：

```text
package/skeleton-custom/skeleton-custom.mk:22: *** No path specified for the custom skeleton
```

原因：误勾选了 `Custom skeleton`，但没有填写 skeleton 路径。

修复：

```bash
make menuconfig
```

进入：

```text
System configuration
  Custom skeleton = 取消勾选
```

本项目不需要 Custom skeleton，只需要：

```text
Root filesystem overlay directories = ../br2-external/board/rat-monitor/rpi3/rootfs-overlay
```

### 25.6 `/dev/i2c-3`不存在

检查：

```bash
dmesg | grep -Ei 'overlay|i2c|gpio'
ls /proc/device-tree/
```

确认：

- Overlay被复制到正确目录；
- `config.txt`中的名字与`.dtbo`文件一致；
- 内核启用了`i2c-gpio`；
- GPIO4和GPIO5没有被其他功能占用。

### 25.7 MLX90640在低速下可读，高速下报错

检查：

- 线缆是否过长；
- 上拉电阻是否合理；
- 是否使用3.3 V电平；
- 电源去耦是否充分；
- 将`clock-frequency`暂时降至400000验证；
- 查看驱动是否正确处理重复起始条件和I2C块读取。

实验笼附近线缆较长时，稳定性通常比理论最高速更重要。

### 25.8 MQTT正常但网页没有数据

依次检查：

```bash
ss -lntp
mosquitto_sub -h 127.0.0.1 -t 'rat-monitor/#' -v
```

确认：

- 1883普通MQTT监听正常；
- 8080 WebSocket监听正常；
- 网页订阅主题与守护进程发布主题一致；
- 浏览器没有连接到`localhost`而实际Broker在树莓派；
- 防火墙和路由允许访问。

## 26. 推荐的Git里程碑

```text
v0.1-rpi-os-wifi
  Raspberry Pi OS Lite 能通过 XM9 WiFi SSH 登录

v0.2-sensor-check
  MLX90640、HTU21D、GPIO17 LED 硬件验证通过

v0.3-paper-system-mqtt-web
  Python 采集、MQTT、Web 热图实时查看完成

v0.4-paper-system-prediction
  树莓派本机加载模型并实时预测核心体温

v0.5-data-training-analysis
  采集、标签对齐、训练、评估、分析闭环完成

v0.6-buildroot-boot
  最小Buildroot系统能够启动并自动连接WiFi

v0.7-device-tree
  I2C-1、I2C-3和LED设备树通过

v0.8-mlx90640-driver
  MLX90640驱动能够稳定输出原始帧

v0.9-driver-userspace-integration
  用户态程序可从驱动接口读取数据并发布MQTT

v1.0-optional-u-boot
  可选U-Boot正式加入启动链

v1.1-stable-demo
  24小时稳定性、数据一致性和安全检查通过
```

## 27. 建议的实际执行顺序

第一次操作时，不要先写驱动。先把论文系统做成完整可用版本，再逐步驱动化。推荐顺序如下：

```text
批次1：第4～5章
目标：无网线条件下，Raspberry Pi OS Lite 能通过 XM9 WiFi 登录

批次2：第5章
目标：I2C 扫到 MLX90640 和 HTU21D，LED 与 MQTT 基础测试通过

批次3：第18～19章
目标：现有 Python 项目在树莓派上运行，手机/电脑能实时看热图

批次4：第17～20章
目标：按论文修正特征、阈值、湿度、边界帧过滤，并完成树莓派本机预测

批次5：第20章
目标：完成采集、标签对齐、训练、评估、分析全流程

批次6：第7～16章
目标：开始 Buildroot、设备树和 MLX90640 驱动化，把底层从 Python I2C 逐步替换为驱动接口

批次7：第21～23章
目标：加入 systemd/Buildroot init 和自动化构建；U-Boot只在稳定后作为可选增强

批次8：第24～26章
目标：完整验收、稳定性测试、打版本
```

一句话原则：先把“论文系统”跑通，再把“底层驱动工程”做深。不要在 MQTT/Web 尚未跑通时调模型；不要在现有 Python 版本还不能预测时就把精力全部放到 U-Boot；不要在传感器 I2C 不稳定时讨论模型精度。这样项目会稳得多，也更容易展示。
