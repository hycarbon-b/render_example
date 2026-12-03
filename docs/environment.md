# 环境说明

面向后续在这台 Windows 本机上工作的 agent。步骤写在这里供按文档安装；写这份说明时没有执行安装、没有运行官方安装脚本、没有下载 Blender 或编译器。

探测日期以仓库脚手架写入时的本机状态为准（Asia/Shanghai）：

- 已有：`C:\Users\20651\.local\bin\uv.exe`、`C:\Users\20651\.local\bin\uvx.exe`
- 没有：`blender`、`cmake`、`cl`、`g++`、`clang++`

这些只是当时的命令查找结果。后续 agent 开始安装前应再查一次。

## 目录约定

- `.cursor/mcp.json`：项目级 Blender MCP 骨架。命令指向本机已有的 `uvx.exe`，参数钉住 Python 3.11，并让 uv 优先使用它自己管理的解释器。主机保持 `localhost`，端口 `9876`。文件里没有钥匙。
- `blender/`：以后保存的 `.blend` 与导出的场景放这里。
- `analysis/`：建模分析的文字结论、测量和截图说明放这里。
- `cpp/`：与 Blender 无关的独立渲染程序。构建目录是 `cpp/build/`，已列入 `.gitignore`。
- `docs/dependencies.md`：依赖清单。
- `rendercomp/`：用户已有的课程与 Lucy 导出，保持原样。

## 工作流 A：安装 Blender 与 MCP

官方一键脚本是 `irm https://www.mcp-for-blender.com/install.ps1 | iex`，以及 `uvx mcp-for-blender setup`。它们会改 Cursor 的客户端配置并安装插件。用户没有要求执行安装时，不要运行它们。下面是手动步骤，项目里的 `.cursor/mcp.json` 已经写好，不需要 `setup` 再改一遍。

1. 从 <https://www.blender.org/download/> 安装 Blender 3.0 或更新版本。建议 4.2 LTS。装到默认的 Blender Foundation 目录即可。
2. 确认 `uvx` 仍在 PATH 或 `.cursor/mcp.json` 里的绝对路径上。这台机器目前是 `C:\Users\20651\.local\bin\uvx.exe`。换机器时用 `where.exe uvx` 得到的路径改 `command`。若还没有 uv，用官方方式安装：

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

   不要用 `pip install uv`。装完后新开一个终端。
3. 完全退出 Cursor（包括托盘）再打开本仓库，让它读取 `.cursor/mcp.json`。首次启动 MCP 时，`uvx` 才会下载 `mcp-for-blender` 并准备 Python 3.11。那一步才是安装，本说明没有做。
4. Blender 已安装并且至少打开过一次之后，在终端安装插件：

   ```powershell
   & "C:\Users\20651\.local\bin\uvx.exe" --python 3.11 mcp-for-blender install-addon
   ```

5. 打开 Blender，在 Edit → Preferences → Add-ons 中启用 **Interface: MCP for Blender**。在三维视口按 `N`，打开 **MCP for Blender** 页，启动服务器。默认监听 `localhost:9876`。同一时间只保留一个 MCP 客户端连接。
6. 若 Cursor 报找不到 `uvx`，把 `command` 改成 `where.exe uvx` 的绝对路径后，再次完全退出并打开 Cursor。

### 建模分析时 agent 怎么做

1. 先看插件是否在运行，再读场景摘要，然后才改物体。对应工具是 `get_addon_status`、`get_scene_info`，查看结果用 `look`，建模与测量用 `execute_blender_code`。调用前读当前工具的参数说明。
2. 一次调用做一件可撤销的事。脚本打印简短的结构化结果，不在 Blender 里做长时间的最终渲染；重渲染放到保存副本后的后台 Blender。
3. 把结论写进 `analysis/`，把需要留下的 `.blend` 写进 `blender/`。不要覆盖 `rendercomp/` 里的课程文件，除非用户点名要改。
4. 生成模型、贴图、视频和在线素材库会访问外网并可能需要钥匙。建模分析不使用这些工具，除非用户单独要求。钥匙不要写进仓库、不要写进 `.cursor/mcp.json`。
5. 插件可以在 Blender 里执行任意 Python。保持监听地址为 localhost。需要更严的脚本检查时，在 MCP 的 `env` 里加 `BLENDER_MCP_SAFE_MODE` 为 `1`；这会拦住直接读写文件、启动子进程和联网，普通建模仍然可用。

上游说明：<https://github.com/ahujasid/mcp-for-blender> 。该项目不是 Blender Foundation 官方产品。PyPI 包名现为 `mcp-for-blender`，旧的 `uvx blender-mcp` 仍能启动。

## 工作流 B：安装编译器并单独运行渲染程序

`cpp/src/main.cpp` 是一个光线与球体相交、写出 PPM 的程序，只需要 C++17。它不替代根目录的 `main.cpp`。

1. 安装 CMake 3.16 或更新：

   ```powershell
   winget install --id Kitware.CMake -e
   ```

2. 安装 Visual Studio 2022 Build Tools 或 Visual Studio 2022，工作负载选择“使用 C++ 的桌面开发”。安装界面里确认包含 MSVC 和 Windows SDK。
3. 打开 **x64 Native Tools Command Prompt for VS 2022**，或已经能直接运行 `cl` 的 Developer PowerShell。确认 `cmake` 与 `cl` 都能被找到。
4. 配置、编译、运行：

   ```powershell
   cd /d D:\Workspace_opensource\render_example\cpp
   cmake -S . -B build -G "Visual Studio 17 2022" -A x64
   cmake --build build --config Release
   .\build\bin\mini_render.exe D:\Workspace_opensource\render_example\mini_render.ppm 64 48
   ```

   成功时标准输出一行：`mini_render: wrote ... (64x48) checksum=...`，并在指定路径写出二进制 PPM（P6）。不传参数时，在当前目录写 `mini_render.ppm`，尺寸 64×48。宽和高各自最大 512。

   若本机已经有 Ninja 和 GCC/Clang，而没有 Visual Studio 生成器：

   ```powershell
   cd /d D:\Workspace_opensource\render_example\cpp
   cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
   cmake --build build
   .\build\bin\mini_render.exe
   ```

5. 课程光线追踪是另一条编译线。进入 `rendercomp\rendercomp\code`，那里才有 `Image.h`、`Material.h`、`ImageReader.h` 和 `glm/`。根目录的 `main.cpp` 与它内容相同，但根目录没有这些头文件，不要在仓库根目录编译它。有 MSVC 之后可以在课程目录单独编译，例如：

   ```powershell
   cd /d D:\Workspace_opensource\render_example\rendercomp\rendercomp\code
   cl /nologo /std:c++17 /EHsc /O2 main.cpp /Fe:raytracer.exe
   raytracer.exe result.ppm
   ```

   这条命令会编译用户已有的课程程序，可能运行较久，并写出 `result.ppm`。它不属于 `cpp/mini_render` 的验收。

## 两条工作流的边界

Blender MCP 负责交互建模和场景分析。`mini_render` 负责验证 C++ 工具链，并作为后续独立计算/渲染程序的起点。课程包里的 Lucy 导出和 `code/main.cpp` 保持为已有材料，不并进这个 CMake 工程。
