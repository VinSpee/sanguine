# Sanguine color table

Direction: One bit. Black, white, and one red on a warm off-white ground. The six mode whites appear as swatches and come from `core/look.blood` (`Mode.white`).

## Interface palette

| Name | Hex | RGB (0–255) | Use |
| --- | --- | --- | --- |
| Ground | `#F2F1EE` | 242, 241, 238 | Page ground and app icon tile |
| Black | `#0B0B0B` | 11, 11, 11 | Primary ink, borders, mark outline |
| White | `#FFFFFF` | 255, 255, 255 | Upper mark fill and light surfaces |
| Red | `#CC0000` | 204, 0, 0 | Single accent, mark checker and lower fill |

## Mode whites

Values match `Mode.white` and `Mode.start` in `core/look.blood`.

| Mode | Hex | RGB (0–255) | `Mode.white` (0–1) | Starting gray / dim | Dark theme |
| --- | --- | --- | --- | --- | --- |
| True color | `#FFFFFF` | 255, 255, 255 | `1.0, 1.0, 1.0` | 0 / 0 | No |
| Newsprint | `#F5E0C3` | 245, 224, 195 | `0.96, 0.877, 0.763` | 100 / 4 | No |
| Dusk | `#FFC987` | 255, 201, 135 | `1.0, 0.79, 0.53` | 50 / 0 | No |
| Lamp | `#FFB359` | 255, 179, 89 | `1.0, 0.70, 0.35` | 100 / 0 | No |
| Candle | `#B36100` | 179, 97, 0 | `0.70, 0.38, 0.0` | 100 / 30 | Yes |
| Darkroom | `#CC0000` | 204, 0, 0 | `0.80, 0.0, 0.0` | 100 / 20 | Yes |
