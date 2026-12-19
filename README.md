# FilmGlass · 片名整理

Windows 本地影片批量重命名工具。可用自己的片名表匹配编号，也可以让本机视觉模型根据文件名、内嵌标题和画面文字建议中文译名与原标题。

![FilmGlass 批量对照界面](preview.png)

## 快速开始

在 Windows 10/11 上安装带 Tk 的 Python 3.13，下载并解压源码。在可写目录中打开 PowerShell，运行以下命令。

    python Film.py

选择文件夹后，程序只扫描当前层的视频。在「批量对照」中查看新旧名称，双击编辑，勾选需要改名的影片。「选择全部可改项」仅选择当前筛选下可改名的影片。切换筛选会保留已勾选项。确认预览后点击「重命名」。已有同名文件会跳过。「撤销」每次恢复一项，原名被占用或文件已变化时会跳过。

## 离线用法

- **手动整理**　无需模型。双击影片，填写不含扩展名的新名称。
- **片名表**　把 titles.example.json 复制为 titles.json，放在 Film.py 或 EXE 旁。每条记录按顺序填写中文名、原名、备注、来源。示例文件 DEMO-001.mp4 将得到 DEMO-001 海边来信 - Letters from the Coast.mp4。
- **可选 AI**　安装 FFmpeg 并让 ffmpeg 和 ffprobe 可从 PATH 调用。将 [llama.cpp Windows 发行包](https://github.com/ggml-org/llama.cpp/releases) 解压到程序旁的 engine 文件夹，保留 DLL。将 [Qwen3-VL-2B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) 的 Qwen3VL-2B-Instruct-Q4_K_M.gguf 和 mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf 放在程序旁。未命中片名表时，程序按需启动仅监听 127.0.0.1 的推理进程，每部最多取五帧。模型可能误读或无法识别，请逐项核对。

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
        tools/                  ffmpeg.exe、ffprobe.exe

在项目根目录执行以下命令。根据实际位置修改组件路径。

    ./build.ps1 -Components ../components -Embed -Destination dist/single
    ./build.ps1 -Components ../components -Destination dist/folder
    Copy-Item ../components/runtime dist/folder/runtime -Recurse

只分发 single 中的 EXE 或 folder 中的 EXE 和 runtime。请勿包含 .build 文件夹。选择构建所用的模型和第三方程序时，应另外检查分发许可与源码提供要求。

可通过以下命令运行完整包自检。它在程序目录下创建临时样片，验证抽帧、推理和文件名恢复，并将结果写入 FilmGlass-check.txt。

    Start-Process ./dist/single/FilmGlass.exe -ArgumentList '--self-test' -Wait
