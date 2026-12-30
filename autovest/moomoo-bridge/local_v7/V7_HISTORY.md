# AUTOVEST Local V7 · 开发预览

仅本地模拟。旧版不迁移，不读取 V6 账本。先关闭占用 8768 的旧程序。
Windows Python 3.10+，安装 moomoo-api==10.13.7308 与 tzdata，登录本机 OpenD 11111 后运行 start_v7.bat。
测试使用虚构输入和临时数据库。页面仅监听 127.0.0.1，随机地址请勿分享。
不调用 Claude，不上传账户资料。OpenD 查询仍需券商连接及相应数据权限。
默认查询原有五只美股，仅显示，默认无可交易标的。账户查询失败不会将余额当作零。

## 本地输入
在用户目录 .autovest-v7 下保存 UTF-8 JSON，写入时用临时文件原子替换。
contracts.json 为代码到配置的映射。默认空对象。仅在确认个人使用、实时权限、USD、常规交易时段与合约条款后配置。
股票字段 kind=stock, currency=USD, authorized=true。期权 kind=option，另需 owner 为 US. 开头的正股代码，adjusted=false。
额外代码最多十个。期权须同时返回标准乘数及规模 100，无法确认时拦截。权限由使用者核实，时戳检查不能证明实时授权。
meeting.json 是受信本地输入，并无签名验证，不能证明 AI 真实参会。字段见 test_local.py 的 vote。
必须有唯一 meeting_id、issued 秒级时间戳、精确 code、mode PAPER_ONLY、action BUY 和全部 14 票 APPROVE。
不要导入外部未知审批文件。无自动审批生成器。纸面退出独立运行。
paper.sqlite 存放独立模拟账本，不应放入网盘或版本控制。

## 模拟规则
每约 60 秒检查，开仓审核间隔至少 900 秒。限多头整股与买入标准期权。
起始 USD 300，预算取 21、权益 7% 和现金扣除 240 及预留卖出费用三者最小值。
入场按卖价上浮 0.2%，出场按买价下调 0.2%，每边费用 0.50，金额保守取整到美分。
止损按价格下跌 5%，止盈需上涨 10% 且扣费后盈利。权益按净退出值，低于或等于 240 永久熔断。
报价超过 90 秒、缺失或过期合约不作虚拟结算，权益显示未知并阻止新仓。其他可报价持仓仍检查退出。
常规时段仅检查纽约工作日时钟，无节假日、提前收市、行权或公司行动处理。到期前 24 小时尝试模拟平仓。
无法保证成交。日志仅保留最近 2000 条。不要用于真实交易。

## V7.1 更新（以本节为准）
自动运行路径不再读取 meeting.json，改为 committee.json 的本地规则审批。默认关闭自动开仓。
详见 V7.1_CHANGELOG.md。离线演示运行 python demo_offline.py，不需要券商登录。

## V7.2 重要更新（覆盖上方旧启动及统计说明）
默认启动完全离线，双击 start_v72.bat。新运行路径使用 runtime.py，见 V7.2_CHANGELOG.md。只读行情必须显式启动 start_readonly_opend.bat。审计数据保存在原 SQLite 账本内。自动开仓默认关闭；先运行 python -m unittest -v 以及 python demo_runtime.py。

## V7.3
14角色协作、任务历史、3D坐标投影办公室及独立本地 Ollama 意见接口已加入。默认启动仍完全离线。详见 V7.3_CHANGELOG.md；双击 office_preview_v73.html 可打开合成示例，无需服务；start_v73.bat 启动实际本地系统。
