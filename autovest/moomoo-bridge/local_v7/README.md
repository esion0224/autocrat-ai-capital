# AUTOVEST V7.4 本地模拟预览

先关闭旧版并备份用户目录下的 .autovest-v7 文件夹。新旧版不要交替写入。Windows Python 3.10+ 需纽约和新加坡时区数据，缺失时运行 python -m pip install tzdata。
双击 start_v74.bat，测试通过后自动打开本机页面。默认离线，保留 V7.3 的 14 角色规则和可选本地意见，详见 V7.3_CHANGELOG.md。无须 Vercel 访问码。不得分享随机本机 URL。
运行 python demo_workforce.py 生成 office_preview_v74.html，双击查看合成办公室。运行 python -m unittest -q 和 node test_office_js.cjs 验证。

## 日历
纽约时间 09:30 至 16:00，提前收市日统一截止 13:00，结束时刻不包含在内。仅保守采用 NYSE 股票核心时段，未覆盖特别期权时段、临时停牌、临时休市和其他市场差异。
来源 https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx
离线表只覆盖 2026 至 2028，超出范围暂停。默认仍要求逐日核准。可在 .autovest-v7/committee.json 设置 use_nyse_calendar 为布尔值 true，允许使用计划时段。手工 verified_sessions 日期键为 YYYY-MM-DD，值为纽约午夜起算的收市分钟，可缩短时段，不可延长或放开休市日。无效当日设置暂停。日历选项不启用模拟开仓。计划时段只作参考，不证明行情有效或已获许可。
独立开关 local_paper_auto 默认 false。缺少证据或权限时不开仓。只读 OpenD 需另行核实授权、版本 moomoo-api==10.13.7308 和本机登录状态，使用 start_readonly_opend.bat。不会向券商发出订单。不调用云端 Claude，不上传账户。未经 Windows 和真实 OpenD 联调。
V7_HISTORY.md 仅为最初版本的历史说明，旧版 meeting.json 不作为当前调度器审批入口。
