# OMSI 2 车辆补丁

OMSI 2 / openOMSI 的车辆补丁。这里只放自己写的脚本、参数和安装程序，不含任何付费 DLC 的模型、录音、贴图或原版脚本。
补丁在你自己的电脑上从已安装的 DLC 生成新车，所以需要自己拥有对应的 DLC。原版车辆只读、不改。

| 补丁 | 内容 | 需要 |
|---|---|---|
| [b5lh-london](b5lh-london/) | 伦敦 Volvo B5LH / B5TL / B8TL：I-Shift 混动逻辑、后排发动机声、6 速手动版（混动和纯柴油）、350 马力的 B8TL（自动和手动） | OMSI 2 Add-On Masterbus Gen 3 Pack |

## 经验文档

[agent_skills](agent_skills/) 里是做 OMSI 内容的经验总结，人和 AI 助手都可以读。目前有[制作地图](agent_skills/omsi-map/SKILL.md)，实例是[香港大屿山 3M 线](agent_skills/omsi-map/lantau-3m.md)。这些只是文档，不会出现在安装程序里。

## 安装

1. 下载 `OMSI2-Patches-Setup.exe`（[Releases](https://github.com/lamdalamda/OMSI2-Patches/releases)），直接运行，不需要装 Python。
2. 程序会自动找到 openOMSI 正在使用的 OMSI 2 文件夹，或 Steam 里的 OMSI 2。找不到时点“浏览”选择。
3. 勾选补丁，点“安装 / 更新”。以后用新版再装一次就是更新，也可以在这里卸载。

补丁装在 OMSI 2 的 `Vehicles` 里，openOMSI 和原版 OMSI 2 都从那里读取车辆。
程序没有数字签名：

- Windows 第一次运行时可能会弹出 SmartScreen 提示。
- 开启了“智能应用控制”的 Windows 11 可能会直接拦截，提示“应用程序控制策略已阻止此文件”。这时请用下面的源码方式，不必为它关闭保护。

源码方式需要 Python 3.12 以上。下载本仓库，在它的文件夹里运行：

```powershell
python installer/app.py
```

## 增加一个补丁

新建一个文件夹，放入 `patch.json`，安装程序就会自动列出它：

```json
{
  "name": "列表里显示的名称",
  "about": "一句说明",
  "needs": "需要的 DLC",
  "script": "build.py",
  "output": "Vehicles 里生成的文件夹名"
}
```

`script` 要有 `main(argv)`，参数是游戏文件夹，加上：

- `--check`：只检查 DLC，不写文件
- `--update`：刷新已安装的补丁
- 不带选项：全新安装

出错时用 `sys.exit("原因")`。生成的文件夹里必须有一个名为 `.omsi2-patches` 的文件，安装程序只会更新和卸载带这个标记的文件夹。
用到第三方库时，在同一文件夹放 `requirements.txt`。

打包：

```powershell
pip install pyinstaller
python installer/make_exe.py
```

推送到 `main` 时 GitHub 会自动打包一次；推送 `v1.0` 这样的标签会同时发布到 Releases。
