# AUTOVEST V7.7 本地模拟预览

先关闭旧版并备份用户目录下的 .autovest-v7 文件夹。新旧版不要交替写入。Windows Python 3.10+ 需纽约和新加坡时区数据，缺失时运行 python -m pip install tzdata。
双击 start_v77.bat，测试通过后自动打开本机页面。默认离线，保留 V7.3 的 14 角色规则和可选本地意见，详见 V7.3_CHANGELOG.md。无须 Vercel 访问码。不得分享随机本机 URL。
运行 python demo_workforce.py 生成 office_preview_v77.html，双击查看合成办公室。运行 python -m unittest -q 和 node test_office_js.cjs 验证。

## 日历
纽约时间 09:30 至 16:00，提前收市日统一截止 13:00，结束时刻不包含在内。仅保守采用 NYSE 股票核心时段，未覆盖特别期权时段、临时停牌、临时休市和其他市场差异。
来源 https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx
离线表只覆盖 2026 至 2028，超出范围暂停。默认仍要求逐日核准。可在 .autovest-v7/committee.json 设置 use_nyse_calendar 为布尔值 true，允许使用计划时段。手工 verified_sessions 日期键为 YYYY-MM-DD，值为纽约午夜起算的收市分钟，可缩短时段，不可延长或放开休市日。无效当日设置暂停。日历选项不启用模拟开仓。计划时段只作参考，不证明行情有效或已获许可。
独立开关 local_paper_auto 默认 false。缺少证据或权限时不开仓。只读 OpenD 需另行核实授权、版本 moomoo-api==10.13.7308 和本机登录状态，使用 start_readonly_opend.bat。不会向券商发出订单。不调用云端 Claude，不上传账户。未经 Windows 和真实 OpenD 联调。
V7_HISTORY.md 仅为最初版本的历史说明，旧版 meeting.json 不作为当前调度器审批入口。

## V7.7 办公室
打开 office_preview_v77.html 可离线查看合成演示。采用本地三维网格和深度缓冲绘制。拖动旋转和调整俯仰，放大后拖动平移，复位返回全景。斜视角仅标记选中的员工，转到正面可见全部岗位。CEO 1 席、投资研究 6 席、风控合规 3 席、交易 2 席、技术数据 2 席，四部门各另设两个预留工位，共22个工位，会议室另有22席。预留工位无任务、投票或模型权限。调整了部门归属，没有更改审核依赖或历史记录。
运行版使用本地 /data 每 5 秒读取最新会议。最近 90 秒内新出现的 READY 会议按已存任务顺序触发一次约 19 秒的压缩回放，已阻塞的会议可手动回放。减少动态效果偏好下关闭自动回放。页面刷新间隔内仅保留最新会议。动画包含集体汇报及返岗，路径是示意，可能有员工重叠。不是实时模型遥测，不会触发下单。现有文字意见仍单独显示。
