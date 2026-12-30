# AUTOVEST V7.8 本地模拟预览

先关闭旧版并备份用户目录下的 .autovest-v7 文件夹。新旧版不要交替写入。Windows Python 3.10+ 需纽约和新加坡时区数据，缺失时运行 python -m pip install tzdata。
双击 start_v78.bat，测试通过后自动打开本机页面。默认离线，保留 V7.3 的 14 角色规则和可选本地意见，详见 V7.3_CHANGELOG.md。无须 Vercel 访问码。不得分享随机本机 URL。
运行 python demo_workforce.py 生成 office_preview_v78.html，双击查看合成办公室。运行 python -m unittest -q 和 node test_office_js.cjs 验证。

## 日历
纽约时间 09:30 至 16:00，提前收市日统一截止 13:00，结束时刻不包含在内。仅保守采用 NYSE 股票核心时段，未覆盖特别期权时段、临时停牌、临时休市和其他市场差异。
来源 https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx
离线表只覆盖 2026 至 2028，超出范围暂停。默认仍要求逐日核准。可在 .autovest-v7/committee.json 设置 use_nyse_calendar 为布尔值 true，允许使用计划时段。手工 verified_sessions 日期键为 YYYY-MM-DD，值为纽约午夜起算的收市分钟，可缩短时段，不可延长或放开休市日。无效当日设置暂停。日历选项不启用模拟开仓。计划时段只作参考，不证明行情有效或已获许可。
独立开关 local_paper_auto 默认 false。缺少证据或权限时不开仓。只读 OpenD 需另行核实授权、版本 moomoo-api==10.13.7308 和本机登录状态，使用 start_readonly_opend.bat。不会向券商发出订单。不调用云端 Claude，不上传账户。未经 Windows 和真实 OpenD 联调。
V7_HISTORY.md 仅为最初版本的历史说明，旧版 meeting.json 不作为当前调度器审批入口。

## V7.8 办公室
打开 office_preview_v78.html 可离线查看合成演示。采用本地三维网格和深度缓冲绘制。拖动旋转和调整俯仰，放大后拖动平移，复位返回全景。斜视角仅标记选中的员工，转到正面可见全部岗位。CEO 1 席、投资研究 6 席、风控合规 3 席、交易 2 席、技术数据 2 席，四部门各另设两个预留工位，共22个工位，会议室另有22席。预留工位无任务、投票或模型权限。调整了部门归属，没有更改审核依赖或历史记录。

## V7.8 运行与恢复
双击 start_v78.bat 运行测试及前台本地服务。默认不连接 OpenD 或模型。电脑须保持唤醒，关闭窗口或 Ctrl+C 停止。端口 8768 已占用时不启动第二份。仅在进程异常退出时等待 5、15、45 秒，最多重启三次。非系统服务，不修改开机启动。不会重启挂起的程序或绕过审计熔断。运行版每 2 秒查询本机状态。模型进程每 2 秒更新活动记录，超过 8 秒无更新标为中断，不自动重发。仅显示最新会议的意见，后续会议取代旧会议后，停止发起旧会议剩余请求。
若已安装可信离线 Ollama 且已经确认离线，参照 V7.3_CHANGELOG.md 设置并单独启动 start_local_advisory.bat，启用前先验证本机模型。请求按角色顺序执行。处理中包含本地模型预检和等待响应，不能据此推断推理速度。意见不能改变交易规则或触发下单。完成后对应人员向会议室移动为交付示意。全体会议仅手动回放，独立演示版自动播放。静态演示中可点“演示员工工作同步”查看合成数据的完成、失败、中断。不会调用模型。
已进行临时账本、模拟模型服务与界面测试，真实模型、OpenD 行情、Windows 连续运行仍需实机核验。
