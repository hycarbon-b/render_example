# 依赖清单

本清单只描述后续安装时需要的东西。脚手架任务没有安装、下载或编译其中任何一项。仓库里不放密钥；Tripo、Meshy、Hunyuan、Sketchfab 等生成服务的钥匙只留在本机 Blender 插件界面或操作系统的秘密存储里。

## 工作流 A：Blender + MCP 建模分析

| 组件 | 要求 | 用途 | 本仓库是否已包含 |
| --- | --- | --- | --- |
| Blender | 3.0 或更新。建议 4.2 LTS；当前插件也可在 5.x 使用。高斯世界工具需要 5.3+ | 建模、场景检查、视口/渲染取证 | 否。本机探测时也没有 `blender` 命令 |
| uv / uvx | 官方安装包提供的 `uvx`，不要用 `pip install uv` | 启动 MCP 服务、安装 Blender 插件 | 本机已有 `C:\Users\20651\.local\bin\uv.exe` 与 `uvx.exe`。仓库不捆绑该程序 |
| Python | 3.10 或更新；MCP 配置钉在 3.11，并由 uv 自己管理解释器 | 运行 `mcp-for-blender` | 由首次执行 `uvx` 时解析，本任务未执行 |
| mcp-for-blender | PyPI 包。旧名 `blender-mcp` 仍能启动，新安装使用 `mcp-for-blender` | Cursor 与 Blender 之间的 MCP 服务，以及 Blender 内的插件 | 否。配置骨架在 `.cursor/mcp.json` |
| Cursor | 能读取项目级 `.cursor/mcp.json` 的版本 | 后续 agent 调用 MCP 工具 | 运行 agent 的客户端，不写入仓库 |

插件默认只监听 `localhost:9876`。`execute_blender_code` 会在正在打开的 Blender 里执行 Python。分析建模时保持默认本地监听，不要把端口暴露到公网。

建模分析本身不需要第三方生成服务。`generate_3d`、`generate_image`、`generate_video`、`search_assets` 会访问外部服务，只有用户明确要求并自行配置钥匙后才使用。

## 工作流 B：独立 C++ 渲染程序

| 组件 | 要求 | 用途 | 本仓库是否已包含 |
| --- | --- | --- | --- |
| CMake | 3.16 或更新 | 生成 `cpp/` 的构建目录 | 否。本机探测时没有 `cmake` |
| C++17 编译器 | Windows 上优先使用 Visual Studio 2022 的 MSVC（含“使用 C++ 的桌面开发”）。已有 MinGW 或 Clang 时也可以 | 编译 `cpp/src/main.cpp` | 否。本机探测时没有 `cl`、`g++`、`clang++` |
| 第三方库 | 无 | `mini_render` 只用标准库 | 不适用 |

`cpp/` 不链接 GLM，也不读取 `rendercomp` 里的网格。

## 已在仓库中、但不是本脚手架安装的内容

| 路径 | 说明 |
| --- | --- |
| `main.cpp` | 课程光线追踪源文件。与 `rendercomp/rendercomp/code/main.cpp` 的 SHA-256 相同：`8A0023343745477B618BA57408BE12EE7D01A373500BDECFFD5A332E4BD733E3` |
| `rendercomp/rendercomp/code/` | 同一份 `main.cpp`，旁边有 `Image.h`、`Material.h`、`ImageReader.h` 和头文件库 `glm/`。课程程序要从这个目录编译 |
| `rendercomp/rendercomp/Lucy_RayTracer_Export/` | Lucy 场景的 C++ 重建材料，自带说明 |
| `rendercomp/rendercomp/course_materials/` | 课程 PDF |
| `rendercomp/__MACOSX/` | macOS 压缩包残留，不是源码 |

课程程序依赖的是已经解压在 `code/glm` 里的头文件，不需要再下载 GLM。本脚手架的 CMake 工程不编译那份课程程序，避免在缺少编译器时改动现有源码。
