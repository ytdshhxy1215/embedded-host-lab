# 嵌入式上位机实训

用 Python 和 PyQt6 做一台与模拟设备双向通信的桌面上位机。仓库记录课程项目的开发过程，方便验收与交流。当前代码是可运行的起步包基线，窗口一次只能连接一个方向。下一阶段的 ICU-404 设计将 A 生理监测与 B 机器人仿真整合在同一窗口。双路联动和漫画尚未实现。

[查看提交历史](https://github.com/ytdshhxy1215/embedded-host-lab/commits/main/) · [项目审计日志](AUDIT.md) · [审计检查](https://github.com/ytdshhxy1215/embedded-host-lab/actions/workflows/audit.yml)

## 设计和验收

[技术手册总览](docs/README.md) · [系统接口](docs/01-system.md) · [联动与分镜](docs/02-linkage.md) · [逐项验收](docs/03-acceptance.md)

离线工作表的生成方法见技术手册。原版测试通过的范围和新版待测项目分开记录。

## 换一台电脑运行

准备好能运行 Linux 容器的 Docker 和 Compose v2 或更新版本。下载并解压仓库，或使用 Git 克隆。首次构建需要联网获取基础镜像和 Debian 软件包。在含有 `compose.yaml` 的目录执行

```sh
docker compose up -d --build --wait
```

打开 [本机上位机桌面](http://127.0.0.1:6080/)。浏览器通过 noVNC 操作容器内的 PyQt6 窗口。两套仿真器均已启动，不需要实体开发板或宿主机 Python。

1. 选 A 或 B，保留默认 IP 和端口，点「连接下位机」。
2. 等日志滚动至少 10 帧，点「发送测试指令」。A 调至 15 Hz，B 运动并闭合夹爪。选 B 可再点「紧急停止」。
3. 断开后点「查询最近 10 条 SQLite 记录」，查看带时间戳的日志。原版两个方向共用历史表。切换方向前先断开。
4. 在另一个终端执行 `docker compose logs -f desktop` 可见仿真器回显。关闭浏览器不会停止采集。用 `docker compose down` 停止，保留命名卷 `history`。

桌面仅在本机发布，无密码，请勿暴露到公网。端口冲突时可设置 `LAB_PORT`，默认 6080。容器默认时区为 `Asia/Shanghai`，可用 `LAB_TZ` 覆盖。新机器从空库开始，Git 不同步历史数据。修改底座后重新执行启动命令即可重新构建。新增依赖或资源时同步维护 Dockerfile 和 .dockerignore，并在交付前重新验证。

## 原版两个方向的功能范围

| 方向 | 仿真器上报 | 个人界面需要完成 |
| --- | --- | --- |
| A 生理监测 · 9001 | 心电采样点、心率、血氧、体温 | 实时心电波形、数值和超限提醒，支持 1–50 Hz 调频。连接后每 20 秒的第 14–18 秒会出现模拟异常 |
| B 机器人遥操作 · 9002 | 三关节角、夹爪、俯仰与横滚、三路触觉力、急停状态 | 设置角度和夹爪，显示姿态和力，急停锁定、复位归零 |

两个方向都要支持连接、断开、日志、指令回显、历史回查和可靠退出。原版底座提供预设指令与文本看板，仍需完成选题交互、报警或安全联动，以及报告要求的历史弹窗或表格。

## 代码导览

课程代码位于 `嵌入式上位机实训起步包12.23`。课件、作业原文、环境说明与提示词文档保留在本机，仓库暂未添加开源许可证。

| 文件 | 作用 |
| --- | --- |
| `test_env.py` | 验证 Qt 弹窗和 pyqtgraph 导入 |
| `demo1_skeleton.py`、`demo2_controls_qss.py` | 布局、信号、控件联动、二次确认和 QSS |
| `demo3_thread_json.py`、`demo4_plot_sqlite.py` | 线程、拆分与合并数据帧、曲线、报警和降频写库 |
| `02_下位机仿真器` | `sim_medical.py` 和 `sim_robot.py` 提供本地 TCP 服务 |
| `03_上位机最小工程底座` | `main.py` 管界面，`tcp_worker.py` 管收发与校验，`db_manager.py` 管 SQLite，`requirements.txt` 列出最低依赖 |

移植时备份原版，依次迁入布局、接收刷新、接通指令和查库。保留命令队列、换行分帧、校验和、断开与发送信号的 DirectConnection、固定数据库路径和退出等待。每 10 帧保存一次，波形使用最多 100 点的缓冲区更新已有曲线。

## 本机 Python 开发

Windows PowerShell 在仓库根目录执行。首次配置使用 Python 3.13，PyCharm 解释器选择根目录下的 `.venv\Scripts\python.exe`。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\test_env.py
```

已配好环境时，在两个终端分别启动仿真器和主窗口。选 B 时将第一行的文件名换成 `sim_robot.py`。

```powershell
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\02_下位机仿真器\sim_medical.py
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\03_上位机最小工程底座\main.py
```

本机使用锁定的 pip 依赖，容器使用 Debian 自带的 Python 3.13 与 Qt 包。运行基线自检前释放本机的 9001、9002 端口。测试使用临时数据库，覆盖自检、四个示例、双向指令、急停、写库和查询。后续界面变化时同步调整测试。

```powershell
.\.venv\Scripts\python.exe tools/smoke.py
docker compose run --rm --no-deps desktop python3 tools/smoke.py
```

## 后续交付

- **静态原型**。使用 PyQt6 布局管理器，先不接网络、线程和数据库。保留初版和两轮具体修改，记录选择原因。打包独立的 `ui_prototype.py`、`prompt_log.md`、`round1.png` 和 `final.png`。
- **报告**。写清使用场景、移植改动和至少两条真实问题的报错、原因与解决过程。准备正常刷新、异常联动、仿真器收到指令、历史查询四张实测图。
- **验收**。只打包 03 目录，排除虚拟环境、缓存和 `main_origin.py`。另交 2–3 分钟有声 MP4，同屏展示联调、异常、拖窗和查库，再放大讲解两处关键代码。含个人信息的提交件留在本机。

## 如何保留历史

一次提交完成一件事。新克隆首次参与开发时执行 `git config core.hooksPath .githooks`。从仓库根目录追加日志，写清动作、原因、验证及遗留问题。更正单独追加一条，注明原记录。不要写入隐私信息。

```sh
python tools/audit.py append "本次提交标题" "改动、原因、验证结果"
git add AUDIT.md
# 另行 git add 本次涉及的文件
git commit -m "本次提交标题"
python tools/audit.py history
```

本地钩子比较暂存区与上次提交，GitHub Actions 检查主线每次提交。主分支禁止强推、删除和合并提交，要求通过 `append-only` 检查。发布时先把同一提交推到检查分支，等该提交的检查成功，再快进主分支。不要改写已发布的历史。

```sh
git push origin HEAD:verify
# 等待 GitHub Actions 中 verify 对应提交的 append-only 成功
git push origin HEAD:main
```

Git 的保护范围是提交历史。单人维护的 Windows 工作区还可以执行 `powershell -File tools/protect-audit.ps1` 启用本机 NTFS 保护，之后用上面的 Python 命令追加。脚本对当前账户禁止覆盖、删除与改名，在仓库根目录禁止通过父目录权限删除子项（不继承，普通文件仍按自身删除权限处理）。这可能阻止 Git 拉取或切换到会替换日志的版本，多人协作可另用普通克隆。文件权限不会随克隆传播，管理员能变更保护规则。SQLite 保存模拟遥测，与项目审计日志分开。
