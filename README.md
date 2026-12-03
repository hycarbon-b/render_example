# render_example

本仓库用来在同一台 Windows 机器上做两件彼此独立的事：用 Blender 和 MCP 做建模分析，以及编写、单独编译、运行 C++ 计算与渲染程序。

仓库里已经有一份课程光线追踪源码和 Lucy 场景导出。这次只补了环境脚手架：说明、依赖清单、Cursor 的 Blender MCP 配置，以及一个不依赖第三方库的 C++ 示例。没有安装 Blender、MCP 包、编译器，也没有运行安装脚本或下载大文件。

## 目录结构

```
render_example/
  README.md                 本说明
  AGENTS.md                 分析交付约定（HTML）
  .gitignore                构建产物、压缩包残留、密钥文件名
  .cursor/mcp.json          Blender MCP 配置骨架（无密钥）
  main.cpp                  已有课程光线追踪源码，未修改
  blender/                  以后放置 .blend 与导出
  analysis/                 以后放置建模分析结论
  cpp/
    CMakeLists.txt          独立示例的构建
    src/main.cpp            最小球体渲染程序 mini_render
  docs/
    environment.md          本机环境与安装步骤
    dependencies.md         依赖清单
  rendercomp/               已有课程包，未修改
    rendercomp/code/        课程 main.cpp、头文件和 glm
    rendercomp/Lucy_RayTracer_Export/
    rendercomp/course_materials/
    __MACOSX/               解压残留，不是源码
```

根目录 `main.cpp` 与 `rendercomp/rendercomp/code/main.cpp` 内容相同。头文件 `Image.h`、`Material.h`、`ImageReader.h` 和 `glm/` 只在 `rendercomp/rendercomp/code/` 旁边。Lucy 导出的读法以其目录里的 README 为准。

## 工作流 A：Blender + MCP 建模分析

目标是让后续 agent 在本机 Blender 里查看和修改场景，并把结论写到 `analysis/`。

安装时按 `docs/environment.md` 的手动步骤做，不要先跑官方一键脚本。摘要如下：

1. 安装 Blender 3.0 或更新版本，建议 4.2 LTS：<https://www.blender.org/download/>。
2. 本机已有 uv：`C:\Users\20651\.local\bin\uvx.exe`。没有的机器用 `winget install --id=astral-sh.uv -e`，不要用 pip 装 uv。
3. 完全退出并重新打开 Cursor，使它加载 `.cursor/mcp.json`。该文件启动 `uvx --python 3.11 mcp-for-blender`，连接 `localhost:9876`。首次启动才会下载 MCP 包。
4. Blender 装好后执行 `uvx --python 3.11 mcp-for-blender install-addon`，在偏好设置里启用 **Interface: MCP for Blender**，在视口侧栏启动服务器。
5. agent 先读场景，再做一次可撤销的修改，并用视口或渲染确认。结论写入 `analysis/`，场景文件写入 `blender/`。

在线生成模型和素材库需要用户自己的钥匙，建模分析不使用它们，钥匙也不进入 Git。

## 工作流 B：独立 C++ 渲染程序

`cpp/` 是一条单独的工具链。程序用 C++17 标准库做一次光线与球体相交，写出 PPM，并在标准输出打印校验和。它不编译根目录的 `main.cpp`，也不链接 `rendercomp` 里的 GLM。

本机目前没有 CMake 和 C++ 编译器。安装与命令的完整写法在 `docs/environment.md`。编译运行的最短路径：

```powershell
winget install --id Kitware.CMake -e
```

另外安装 Visual Studio 2022，并勾选“使用 C++ 的桌面开发”。然后在 x64 Native Tools 命令行中：

```powershell
cd /d D:\Workspace_opensource\render_example\cpp
cmake -S . -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
.\build\bin\mini_render.exe D:\Workspace_opensource\render_example\mini_render.ppm 64 48
```

可执行文件固定在 `cpp\build\bin\mini_render.exe`。参数是可选的输出路径、宽度、高度；默认在当前目录写 `mini_render.ppm`，尺寸 64×48。成功时打印一行 `mini_render: wrote ... checksum=...`。

课程程序若要单独编译，在 `rendercomp\rendercomp\code` 里对那份 `main.cpp` 调用 `cl`，因为头文件在那个目录。不要在仓库根目录编译同名的 `main.cpp`。

## 更多说明

- Agent 如何用 HTML 交付分析：`AGENTS.md`
- 环境与边界：`docs/environment.md`
- 依赖与“仓库里有什么、还缺什么”：`docs/dependencies.md`
- MCP 上游：<https://github.com/ahujasid/mcp-for-blender>
