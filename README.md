# 嵌入式上位机实训

用 Python 和 PyQt6 做一台与模拟设备双向通信的桌面上位机。仓库记录课程项目的开发过程，方便验收与交流。ICU-404 将两个方向放在同一间模拟病房里。启动后默认连接 9001、9002，联动默认关闭。床旁读数来自课程仿真器，不使用真实患者或实体设备。

![双路仿真病房](prototype/ward_live.png)

**在已配置的 Windows 项目根目录启动**　运行 `.\.venv\Scripts\python.exe run_lab.py`。关闭窗口时启动器一并停止自己启动的两台仿真器。若已有仿真器在运行，直接运行 03 下的 `main.py`。

[查看提交历史](https://github.com/ytdshhxy1215/embedded-host-lab/commits/main/) · [项目审计日志](AUDIT.md) · [审计检查](https://github.com/ytdshhxy1215/embedded-host-lab/actions/workflows/audit.yml)

## 设计和验收

[技术手册总览](docs/README.md) · [系统接口](docs/01-system.md) · [联动与分镜](docs/02-linkage.md) · [逐项验收](docs/03-acceptance.md) · [阶段评估](docs/04-review.md) · [代码讲解与录屏指南](docs/05-code-walkthrough.md)

离线工作表的生成方法见技术手册。设计稿中的单屏三栏已调整为病房加两处可点击详情。两路遥测按序号每十帧入库。报警、连接、命令反馈与演出起止单独写入 SQLite。点击监护仪的「历史查询」可翻页、按来源筛选、查看原文或回查演出触发依据。Windows 有本地短提示音和静音控制，容器以屏幕提示为主。双环境十分钟实测与证据范围见阶段评估。

## 换一台电脑运行

准备好能运行 Linux 容器的 Docker 和 Compose v2 或更新版本。下载并解压仓库，或使用 Git 克隆。首次构建需要联网获取基础镜像和 Debian 软件包。在含有 `compose.yaml` 的目录执行

```sh
docker compose up -d --build --wait
```

打开 [本机上位机桌面](http://127.0.0.1:6080/)。其他设备打开 `http://宿主机的可达IPv4地址:6080/`。浏览器通过 noVNC 操作容器内的 PyQt6 窗口。两套仿真器均已启动，不需要实体开发板或宿主机 Python。

1. 点病房左侧监护仪查看心电、心率、血氧和体温，支持 1–50 Hz 调频、静音、原始报文与 SQLite 历史。默认 10 Hz，切换到 50 Hz 能看到更多心电细节。实测版的第二条曲线是血氧趋势，课程仿真器没有提供脉搏波。
2. 点天花板机械臂进入设置，编辑角度和夹爪后应用。按 Esc 或点「返回病房」。底栏保留独立连接、急停和复位。Alt+1、Alt+2 分别直达两个详情页。
3. 「播放演出」从头播放 18 秒，「预览下落」直达 9 秒外景。或在两路在线、A 连续正常 1 秒后点「启用联动」，本轮连续异常满 3 秒或 60 秒内出现 3 次独立异常自动播放一次。中止、断线、急停、手动运动或完播后均需重新启用。漫画只在本地绘制，不下发机械臂运动命令。
4. 在另一个终端执行 `docker compose logs -f desktop` 可见仿真器回显。关闭浏览器不会停止采集。用 `docker compose down` 停止，保留命名卷 `history`。

**访问范围**　Compose 默认在所有 IPv4 接口发布 `0.0.0.0:6080`，无密码，未配置 HTTPS。能访问端口的用户可查看和操作同一个容器桌面。仅限可信网络，勿直接暴露到公网。容器不发布 5900、9001、9002，桌面不与浏览器同步剪贴板。使用 Tailscale 时，另一台设备还需具备到宿主机的网络访问权限。

仅限本机时，在仓库根目录的本地 `.env` 文件写入 `LAB_BIND=127.0.0.1`，再执行上面的启动命令。也可指定单个可用的网卡 IPv4 地址。端口冲突时可设置 `LAB_PORT`，默认 6080。容器默认时区为 `Asia/Shanghai`，可用 `LAB_TZ` 覆盖。新机器从空库开始，Git 不同步历史数据。修改底座后重新执行启动命令即可重新构建。新增依赖或资源时同步维护 Dockerfile 和 .dockerignore，并在交付前重新验证。

### 容器重启后恢复桌面

桌面服务使用 `unless-stopped`。Docker 引擎重启后会重新启动先前运行的服务，手动停止的服务用 `docker compose up -d --wait` 恢复。虚拟屏幕的锁和套接字放在临时文件系统，每次重新启动时创建。SQLite 仍存放在独立的 `history` 卷。

如果浏览器停在断开状态，先用 `docker compose ps` 确认显示 healthy，再刷新页面。只收到网页 HTTP 200 还不能证明桌面在线。若显示 unhealthy，运行 `docker compose logs --tail 80 desktop` 查看启动日志。旧版首次升级需要执行 `docker compose up -d --build --wait`。

## 两个仿真通道

| 方向 | 仿真器上报 | 操作与反馈 |
| --- | --- | --- |
| A 生理监测 · 9001 | 心电采样点、心率、血氧、体温 | 实时心电波形、数值和超限提醒，支持 1–50 Hz 调频。连接后每 20 秒的第 14–18 秒会出现模拟异常 |
| B 机器人遥操作 · 9002 | 三关节角、夹爪、俯仰与横滚、三路触觉力、急停状态 | 设置角度和夹爪，显示姿态和力，急停锁定、复位归零 |

静态作业入口为 03 下的 `ui_prototype.py`，可只带该文件和 PyQt6 运行。它提供固定样例与手动分镜。实时版由 `main.py` 复用同一套画面。迭代截图见 `prototype/`。

## 代码导览

录屏前可以先看 [一分钟讲解稿和源码定位表](docs/05-code-walkthrough.md)。安装技术手册使用的 `markdown-it-py` 后，在仓库根目录执行 `python tools/build_walkthrough.py`，即可生成能离线查看代码片段的 `ICU-404-代码讲解.html`。

课程代码位于 `嵌入式上位机实训起步包12.23`。课件、作业原文、环境说明与提示词文档保留在本机，仓库暂未添加开源许可证。

| 文件 | 作用 |
| --- | --- |
| `test_env.py` | 验证 Qt 弹窗和 pyqtgraph 导入 |
| `demo1_skeleton.py`、`demo2_controls_qss.py` | 布局、信号、控件联动、二次确认和 QSS |
| `demo3_thread_json.py`、`demo4_plot_sqlite.py` | 线程、拆分与合并数据帧、曲线、报警和降频写库 |
| `02_下位机仿真器` | `sim_medical.py` 和 `sim_robot.py` 提供本地 TCP 服务 |
| `03_上位机最小工程底座` | `main.py` 装配窗口与时间轴，`streams.py` 处理双路通信并复用 `tcp_worker.py` 校验，`monitor.py` 判定异常，`fall.py` 绘制下落，`robot_control.py` 处理急停、归零与插值，`db_manager.py` 和 `history.py` 负责异步存储与查询，`sound_fx.py` 生成本地音效 |

原版可回看提交 `319d6c8`。保留命令队列、换行分帧、校验和、断开与发送信号的 DirectConnection、固定数据库路径和退出等待。每 10 帧保存一次，波形使用最多 100 点的缓冲区更新已有曲线。

## 本机 Python 开发

Windows PowerShell 在仓库根目录执行。首次配置使用 Python 3.13，PyCharm 解释器选择根目录下的 `.venv\Scripts\python.exe`。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\test_env.py
```

需要分开查看控制台回显时，在三个终端各运行一行。已用 run_lab.py 启动的同名服务须先关闭。

```powershell
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\02_下位机仿真器\sim_medical.py
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\02_下位机仿真器\sim_robot.py
.\.venv\Scripts\python.exe .\嵌入式上位机实训起步包12.23\03_上位机最小工程底座\main.py
```

本机使用锁定的 pip 依赖，容器使用 Debian 自带的 Python 3.13 与 Qt 包。运行本机双路自检前释放本机的 9001、9002 端口。测试使用临时数据库，覆盖自检、四个示例、双向指令、急停、写库和查询。联动边界可用 `python tools/test_monitor.py` 单独检查。

```powershell
.\.venv\Scripts\python.exe tools/smoke.py
docker compose run --rm --no-deps desktop python3 tools/smoke.py
```

## 验收复测

从仓库根目录执行。单元与窗口集成测试各端包含相同的 37 个用例。容器测试命令只读挂载测试脚本，日常演示无需挂载。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tools -p "test_*.py" -v
docker compose run --rm --no-deps -v "${PWD}/tools:/lab/tools:ro" desktop python3 -B -m unittest discover -s tools -p "test_*.py" -v
```

十分钟压力测试使用临时目录和独立端口，每次完整演出按实际绘制完成数统计。执行以下命令时，建议使用单独的 PowerShell 窗口，关闭窗口后恢复默认显示设置。

```powershell
$env:QT_QPA_PLATFORM="offscreen"
.\.venv\Scripts\python.exe -B tools/soak.py
docker compose run --rm --no-deps -v "${PWD}/tools:/lab/tools:ro" desktop bash -c 'Xvfb :97 -screen 0 1440x900x24 -nolisten tcp -noreset & sleep 0.5; DISPLAY=:97 python3 -u tools/soak.py'
```

录屏时可运行 `.\.venv\Scripts\python.exe tools/lab_console.py` 同屏查看两个原版仿真器的真实输出，再单独启动 03 的 `main.py`。不要同时运行 `run_lab.py`。

## 课程交付清单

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
