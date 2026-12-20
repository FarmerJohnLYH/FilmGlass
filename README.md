# FilmGlass · 片名整理

Windows 本地影片批量重命名工具。可用自己的片名表匹配编号，也可以让本机视觉模型根据文件名、内嵌标题和画面文字建议中文译名与原标题。

[产品主页](https://farmerjohnlyh.github.io/FilmGlass/) · [下载 Windows x64 便携版](https://github.com/FarmerJohnLYH/FilmGlass/releases/latest) · [隐私说明](https://farmerjohnlyh.github.io/FilmGlass/#privacy)

完整便携版已包含离线组件。日常使用推荐 ZIP，完整解压至可写目录后运行 FilmGlass.exe。单文件 EXE 首次和后续启动时均会解压临时组件。程序未做数字签名，可使用同一版本的 SHA256SUMS.txt 核对下载。

![FilmGlass 批量对照界面](preview.png)

## 从源码运行

在 Windows 10/11 上安装 Python 3.13，下载并解压源码。在可写目录中打开 PowerShell，运行以下命令。

    python -m pip install PySide6-Essentials==6.12.1 numpy==2.5.3 tesserocr==2.13.0
    python Film.py

点击「＋ 视频或文件夹」或按 Ctrl+O，可查看文件夹和视频，粘贴路径后按回车可直接进入。双击文件夹进入下一层，按 Ctrl 或 Shift 多选视频，点击「导入所选」。也可点击「导入当前文件夹」一次导入当前层的所有视频，或直接拖入视频和文件夹。在「批量对照」中查看新旧名称，双击编辑，勾选需要改名的影片。「选择全部可改项」仅选择当前筛选下可改名的影片。切换筛选会保留已勾选项。确认预览后点击「重命名」。已有同名文件会跳过。「撤销」每次恢复一项，原名被占用或文件已变化时会跳过。

## 离线用法

识别到文件名中的影片编号时，建议名称会把编号、版本后缀和分卷标记放在片名之前。片名表、片头 OCR 和本地模型共用此规则。手动编辑时仍可自行修改。


- **手动整理**　无需模型。双击影片，填写不含扩展名的新名称。
- **片名表**　把 titles.example.json 复制为 titles.json，放在 Film.py 或 EXE 旁。每条记录按顺序填写中文名、原名、备注、来源。示例文件 DEMO-001.mp4 将得到 DEMO-001 海边来信 - Letters from the Coast.mp4。
- **可选 AI**　安装 FFmpeg 并让 ffmpeg 和 ffprobe 可从 PATH 调用。将 [llama.cpp Windows 发行包](https://github.com/ggml-org/llama.cpp/releases) 解压到程序旁的 engine 文件夹，保留 DLL。将 [Qwen3-VL-2B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) 的 Qwen3VL-2B-Instruct-Q4_K_M.gguf 和 mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf 放在程序旁。未命中片名表时，程序按需启动仅监听 127.0.0.1 的推理进程。

片头扫描最多检查前 3 分钟，每秒低分辨率采样 2 次。程序根据对比度、文字分布和画面变化选择候选片名帧，放大检查横排中文和日文、竖排日文。同一段至少两帧识别一致时才使用 OCR 主标题。若需翻译或未命中，再调用本地模型。模型最多参考 7 帧。把鼠标放在建议名称上可以查看识别依据和命中时间。OCR 建议需手动核对勾选，画面与文字仅在内存中处理。

源码运行时可把 tessdata 目录放在 Film.py 旁。可从 [Tesseract 数据仓库](https://github.com/tesseract-ocr/tessdata) 获取语言包。本版采用 npm 的 @tesseract.js-data/{chi_sim,jpn,jpn_vert} 1.0.0 中的 chi_sim 4.0.0 及 jpn、jpn_vert 4.0.0_best_int，解压 .gz 后使用。模型可能误读或无法识别，请逐项核对。

程序不调用在线识别服务。重命名记录.csv 和 撤销记录.jsonl 保存在程序旁，包含本地路径。请妥善保管，避免共享。仅处理可信视频，使用可信来源的模型和可执行文件。

## 测试与构建

    python -m unittest -v
    python -m pip install pyinstaller==6.22.3
    ./build.ps1

生成的 dist/FilmGlass.exe 内含界面资源。片名表、模型和推理引擎均可另外配置。项目代码采用 MIT 许可，外部工具和模型遵循各自许可。


## 便携构建

完整包可在 Windows x64 上离线使用。单文件版将运行组件临时解压到系统临时目录。文件夹版从旁边的 runtime 读取组件，适合频繁启动。两者均从 EXE 所在目录读取可选的 titles.json，并在此保存 CSV 和撤销日志。按 F1 查看说明。请勿把个人记录打进发布包。

若需构建含模型的版本，在源码目录外准备专用的干净目录 components，只放下列可分发组件，核对上游校验值和各自许可。

    components/
      licenses/                 第三方许可文本
      runtime/
        Qwen3VL-2B-Instruct-Q4_K_M.gguf
        mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf
        engine/                 llama-server.exe 及依赖的 DLL
        tessdata/               chi_sim.traineddata、jpn.traineddata 和 jpn_vert.traineddata
        tools/                  ffmpeg.exe、ffprobe.exe

在项目根目录执行以下命令。根据实际位置修改组件路径。

    ./build.ps1 -Components ../components -Embed -Destination dist/single
    ./build.ps1 -Components ../components -Destination dist/folder
    Copy-Item ../components/runtime dist/folder/runtime -Recurse

只分发 single 中的 EXE 或 folder 中的 EXE 和 runtime。请勿包含 .build 文件夹。选择构建所用的模型和第三方程序时，应另外检查分发许可与源码提供要求。

可通过以下命令运行完整包自检。它在程序目录下创建临时样片，验证抽帧、推理和文件名恢复，并将结果写入 FilmGlass-check.txt。

    Start-Process ./dist/single/FilmGlass.exe -ArgumentList '--self-test' -Wait
