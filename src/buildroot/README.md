# Buildroot 工程说明

这里不放 Buildroot 官方源码，只放本项目的外部树。

推荐做法：

```bash
cd ~/work/rat-monitor
git clone --branch 2025.02.x --depth 1 https://gitlab.com/buildroot.org/buildroot.git
cd buildroot
make BR2_EXTERNAL=/path/to/RAT-MONITOR-PROJECT-MASTER/src/buildroot/br2-external-rat-monitor raspberrypi3_64_defconfig
make BR2_EXTERNAL=/path/to/RAT-MONITOR-PROJECT-MASTER/src/buildroot/br2-external-rat-monitor menuconfig
```

不要修改 Buildroot 官方 `board/` 目录。

