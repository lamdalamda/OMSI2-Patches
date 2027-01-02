# 踏板与挡位浮窗（openOMSI 插件）

录视频用的小浮窗，半透明，没有文字。默认在左下角，右舵车不挡仪表。

从左到右：

- **三根竖条**：离合（蓝）、刹车（橙）、油门（绿）。刹车和油门踩到 90 % 以上变红，离合不变色。
- **挡位**：手动挡车显示 H 挡，球里是挡杆所在的挡位，R 是橙色，N 是灰色。自动挡车显示 N、R 或 D，有挡位数字时写在 D 后面。
- **侧跪和手刹图标**：侧跪时车身图标亮橙色，拉手刹时 P 亮红色，平时是淡白色。

## 安装

1. 把 `pedal_overlay` 整个文件夹放进 openOMSI 的 `Plugins` 文件夹。
2. 在启动器的 Settings → General → Interface & online 里，确认 “Disable plugins” 是关着的。
3. 重新开始一局游戏。

需要 openOMSI 0.3.64 或更新的版本。原版 OMSI 2 不能用。

## 设置

游戏里打开暂停菜单，点 “Pedal overlay”。

| 设置 | 默认 | 说明 |
| --- | --- | --- |
| Opacity % | 75 | 越小越透明 |
| Size % | 100 | 100 % 时 H 挡面板约占 1080p 画面的 174×78 像素，按画面高度缩放 |
| Corner | bottom_left | 放在哪个角 |
| Gear | auto | auto 自动判断；H 固定显示 H 挡；letter 固定显示字母 |

游戏菜单或地图打开时，以及在 VR 里，openOMSI 会隐藏所有插件面板。游戏自带的截图键拍的图里也没有面板，录屏软件录的是窗口画面，不走这个截图键。

## 适用的车

踏板、手刹和自动挡的挡位来自 openOMSI 的接口，所有车都能用。H 挡读的是本仓库手动挡车（`b5lh-london`）的变量 `man_want`；别的手动挡车可以把 Gear 设成 H，最多显示 6 个前进挡。侧跪先问 openOMSI 的接口，再读 Scania Citywide 脚本自己的变量；其他车如果两处都没有，图标就不会亮。

## 修改图片

`make_images.ps1` 画出 `pedal_overlay/img` 里的全部图片，图标是自己画的，没有用任何 DLC 贴图：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File make_images.ps1
```
