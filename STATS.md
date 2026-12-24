# BBNEXDO消消乐 · 玩家数据记录

每天 23:59 (Asia/Shanghai) 自动记一行在 `stats/stats_daily.jsonl`:
当天新增玩家/对局/打开次数 + 累计,外加关卡打完/通关/挑战成绩提交数。
说「调取2026年12月23号的数据」就报那一行。

计数存在 MantleDB(游戏代码里写死的 namespace),页面上不显示:
- 打开次数 `bbnexdo-match3-visits-4454d585`
- 累计玩家 `bbnexdo-match3-players1-35572c-{0..127}` 的 `players/u-` 条目(一个设备记一次)
- 累计对局 `bbnexdo-match3-games1-230838-s{0..255}` 的 `g-` 条目(每开一局记一条)
- 关卡事件 `bbnexdo-match3-events1-e37bbb-s{0..255}` 的 `lf-`(打完)/`lc-`(通关)/`cs-`(挑战成绩提交)

口径是零点:任务被 GitHub 延迟到次日凌晨跑时,`stats/count_stats.py`
按条目自己的时间戳切分,只数目标日零点前的数据。打开次数没有逐次
时间戳,延迟跑时记空值加运行时总数,不冒充零点数。
