# Vendor dependencies

Run:

```bash
./scripts/fetch_melexis_library.sh
make -C src/native
```

This fetches the official Apache-2.0 Melexis MLX90640 library from:

```text
https://github.com/melexis/mlx90640-library
```

The project uses only the calibration API in userspace. Direct I2C access is
performed by the kernel driver through `/dev/mlx90640`.

