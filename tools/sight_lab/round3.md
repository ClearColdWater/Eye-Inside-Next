# 第三轮补测机位（含答案）

[标注结果与复核](round3-results.md) · [打开补测](launch-repeat.cmd) · [操作说明](README.md) · [机位清单](repeat.txt)

第二轮的自适应选题在第一次出现不同回答之后就缩小搜索范围，无法检验相近读数下的判断是否稳定。第三轮把题目提前固定，换用 64 座不同要塞，每座只取一个新机位。所有目标的路径、判定项和有效立体角已经在独立的 Minecraft 存档中核对。四批都覆盖全部 14 个判定项。房型和空分支各有四个新的立体角读数，不要求同一组内的回答单调。

第二列为上轮标注中认不出的最大值和能认出的最小值，单位均为 msr。每个读数只是一次具体判断。52 个房型和空分支机位中，48 个在上轮两次读数之间或端点上，4 个略超出。出口组上轮两次肯定回答都来自右转房，补测覆盖上轮读数和 1/512 实际门槛附近。

| 判定项 | 上轮读数 | 本轮实测 |
|---|---:|---|
| 左转 | 10.134 – 15.460 | 10.134、11.865、13.793、14.937 |
| 图书馆 | 0.238 – 0.459 | 0.226、0.297、0.378、0.408 |
| 传送门房 | 0.534 – 2.953 | 0.534、0.660、1.291、1.816 |
| 空分支 | 21.301 – 42.349 | 21.301、29.172、32.785、40.138 |
| 右转 | 10.134 – 15.460 | 10.134、11.865、13.793、14.937 |
| 监狱 | 8.502 – 17.698 | 8.502、11.049、14.937、17.698 |
| 可分支走廊 | 1.991 – 6.744 | 1.900、2.079、2.721、4.126 |
| 五岔 | 0.553 – 1.133 | 0.553、0.800、0.945、1.133 |
| 螺旋梯 | 19.732 – 29.172 | 19.375、21.301、23.762、29.172 |
| 十字厅 | 1.133 – 1.906 | 1.384、1.556、1.734、1.910 |
| 直梯 | 10.134 – 15.460 | 11.543、13.793、14.937、15.460 |
| 箱子走廊 | 4.121 – 10.134 | 4.121、6.147、7.129、7.750 |
| 短廊 | 26.123 – 48.776 | 29.172、34.770、37.111、48.776 |
| 出口 | 0.693 – 1.080 | 0.864 × 2、0.976 × 2、1.068 × 2、1.425 × 2、1.659 × 2、1.968 × 2 |

## 侧口对照

每对来自不同要塞，分到不同批次。五岔按控制实际开口的槽位判断。核对时还检查了侧墙中心的实机方块，有口为空气，无口为石砖。不同场景的左右方向、装修和背景线索仍可能不同。仅靠这一对不能推断识别概率。

| 有效角 | 父房型 | 有口 | 无口 | 隔门数 |
|---:|---|---|---|---:|
| 0.864 | 可分支走廊 | [r3-14](../../build/sight-tuner-qa/shots/extra-t122.png) | [r3-46](../../build/sight-tuner-qa/shots/extra-t121.png) | 0 |
| 0.976 | 可分支走廊 | [r3-56](../../build/sight-tuner-qa/shots/extra-t020.png) | [r3-24](../../build/sight-tuner-qa/shots/extra-t026.png) | 0 |
| 1.068 | 可分支走廊 | [r3-35](../../build/sight-tuner-qa/shots/extra-t027.png) | [r3-03](../../build/sight-tuner-qa/shots/extra-t123.png) | 1 |
| 1.425 | 五岔 | [r3-19](../../build/sight-tuner-qa/shots/extra-t013.png) | [r3-51](../../build/sight-tuner-qa/shots/extra-t034.png) | 0 |
| 1.659 | 可分支走廊 | [r3-08](../../build/sight-tuner-qa/shots/extra-t022.png) | [r3-40](../../build/sight-tuner-qa/shots/extra-t117.png) | 1 |
| 1.968 | 可分支走廊 | [r3-62](../../build/sight-tuner-qa/shots/extra-t024.png) | [r3-30](../../build/sight-tuner-qa/shots/extra-t118.png) | 0 |

## 逐题截图

链接指向本地自动复核时的画面，图中旧编号仅用于筛题。玩家启动器默认隐藏判定结果。机位均在水平格中心，目标深度为 4–14。59 个采用标准进房点，3 个在门槛处窥视，2 个沿房间中轴移动。比较传送门房和十字厅的结果时需留意这些差异。内部装修、台阶和地形仍可能遮挡视野。

| 截图 | 当前房间 | 机位 | 路径 | 判断目标 | 有效角 |
|---|---|---|---|---|---:|
| [r3-01](../../build/sight-tuner-qa/shots/repeat-t046.png) | 五岔 | 进房 | 左下›前 | 五岔 | 0.945 |
| [r3-02](../../build/sight-tuner-qa/shots/repeat-t073.png) | 左转 | 进房 | 左›前›前 | 短廊 | 29.172 |
| [r3-03](../../build/sight-tuner-qa/shots/extra-t123.png) | 可分支走廊 | 进房 | 右›前›右 | 出口 | 1.068 |
| [r3-04](../../build/sight-tuner-qa/shots/repeat-t110.png) | 左转 | 进房 | 左›前›前 | 右转 | 13.793 |
| [r3-05](../../build/sight-tuner-qa/shots/repeat-t099.png) | 可分支走廊 | 进房 | 前›前›前 | 监狱 | 17.698 |
| [r3-06](../../build/sight-tuner-qa/shots/extra-t004.png) | 可分支走廊 | 进房 | 前›前›前›前›前 | 传送门房 | 1.816 |
| [r3-07](../../build/sight-tuner-qa/shots/repeat-t085.png) | 箱子走廊 | 进房 | 前›前›前 | 螺旋梯 | 21.301 |
| [r3-08](../../build/sight-tuner-qa/shots/extra-t022.png) | 可分支走廊 | 进房 | 左›前›右 | 出口 | 1.659 |
| [r3-09](../../build/sight-tuner-qa/shots/repeat-t103.png) | 箱子走廊 | 进房 | 前›前›前›前 | 左转 | 11.865 |
| [r3-10](../../build/sight-tuner-qa/shots/repeat-t067.png) | 可分支走廊 | 进房 | 右›前›前 | 图书馆 | 0.297 |
| [r3-11](../../build/sight-tuner-qa/shots/repeat-t057.png) | 五岔 | 进房 | 左下 | 箱子走廊 | 6.147 |
| [r3-12](../../build/sight-tuner-qa/shots/repeat-t082.png) | 可分支走廊 | 进房 | 前›前›前 | 空分支 | 29.172 |
| [r3-13](../../build/sight-tuner-qa/shots/repeat-t058.png) | 左转 | 进房 | 左›前›前›前›前 | 可分支走廊 | 1.900 |
| [r3-14](../../build/sight-tuner-qa/shots/extra-t122.png) | 可分支走廊 | 进房 | 前›前›前›右 | 出口 | 0.864 |
| [r3-15](../../build/sight-tuner-qa/shots/repeat-t095.png) | 箱子走廊 | 进房 | 前›前›前 | 直梯 | 14.937 |
| [r3-16](../../build/sight-tuner-qa/shots/extra-t039.png) | 箱子走廊 | 窥视 | 前›前›前›前›前›前 | 十字厅 | 1.910 |
| [r3-17](../../build/sight-tuner-qa/shots/repeat-t075.png) | 箱子走廊 | 进房 | 前›前 | 短廊 | 48.776 |
| [r3-18](../../build/sight-tuner-qa/shots/extra-t096.png) | 可分支走廊 | 进房 | 左›前›前›前 | 监狱 | 8.502 |
| [r3-19](../../build/sight-tuner-qa/shots/extra-t013.png) | 十字厅 | 进房 | 右›左下 | 出口 | 1.425 |
| [r3-20](../../build/sight-tuner-qa/shots/repeat-t108.png) | 可分支走廊 | 进房 | 前›前 | 右转 | 10.134 |
| [r3-21](../../build/sight-tuner-qa/shots/repeat-t084.png) | 可分支走廊 | 进房 | 右›前›前 | 螺旋梯 | 19.375 |
| [r3-22](../../build/sight-tuner-qa/shots/repeat-t060.png) | 可分支走廊 | 进房 | 前›前›前›前 | 可分支走廊 | 4.126 |
| [r3-23](../../build/sight-tuner-qa/shots/extra-t093.png) | 左转 | 进房 | 左›前 | 直梯 | 15.460 |
| [r3-24](../../build/sight-tuner-qa/shots/extra-t026.png) | 右转 | 进房 | 右›前›前›左 | 出口 | 0.976 |
| [r3-25](../../build/sight-tuner-qa/shots/repeat-t003.png) | 五岔 | 窥视 | 右上 | 传送门房 | 1.291 |
| [r3-26](../../build/sight-tuner-qa/shots/extra-t104.png) | 可分支走廊 | 进房 | 右›前›前 | 左转 | 13.793 |
| [r3-27](../../build/sight-tuner-qa/shots/repeat-t066.png) | 箱子走廊 | 进房 | 前›前›前 | 图书馆 | 0.226 |
| [r3-28](../../build/sight-tuner-qa/shots/repeat-t083.png) | 可分支走廊 | 进房 | 前›前 | 空分支 | 40.138 |
| [r3-29](../../build/sight-tuner-qa/shots/repeat-t051.png) | 箱子走廊 | 进房 | 前›前 | 箱子走廊 | 4.121 |
| [r3-30](../../build/sight-tuner-qa/shots/extra-t118.png) | 五岔 | 进房 | 右下›前›左 | 出口 | 1.968 |
| [r3-31](../../build/sight-tuner-qa/shots/repeat-t044.png) | 左转 | 进房 | 左›前 | 五岔 | 0.553 |
| [r3-32](../../build/sight-tuner-qa/shots/repeat-t041.png) | 监狱 | 进房 | 前 | 十字厅 | 1.384 |
| [r3-33](../../build/sight-tuner-qa/shots/repeat-t071.png) | 可分支走廊 | 进房 | 前›前›前 | 图书馆 | 0.408 |
| [r3-34](../../build/sight-tuner-qa/shots/repeat-t047.png) | 可分支走廊 | 进房 | 前›前 | 五岔 | 1.133 |
| [r3-35](../../build/sight-tuner-qa/shots/extra-t027.png) | 可分支走廊 | 进房 | 右›前›左 | 出口 | 1.068 |
| [r3-36](../../build/sight-tuner-qa/shots/repeat-t002.png) | 十字厅 | 中轴 9 格 | 左›左 | 传送门房 | 0.660 |
| [r3-37](../../build/sight-tuner-qa/shots/repeat-t092.png) | 可分支走廊 | 进房 | 前›前›前›前 | 直梯 | 13.793 |
| [r3-38](../../build/sight-tuner-qa/shots/repeat-t088.png) | 五岔 | 进房 | 前›前 | 螺旋梯 | 23.762 |
| [r3-39](../../build/sight-tuner-qa/shots/repeat-t059.png) | 箱子走廊 | 进房 | 前›前›前›前 | 可分支走廊 | 2.721 |
| [r3-40](../../build/sight-tuner-qa/shots/extra-t117.png) | 可分支走廊 | 进房 | 左›前›右 | 出口 | 1.659 |
| [r3-41](../../build/sight-tuner-qa/shots/repeat-t080.png) | 箱子走廊 | 进房 | 前›前 | 空分支 | 32.785 |
| [r3-42](../../build/sight-tuner-qa/shots/repeat-t109.png) | 箱子走廊 | 进房 | 前›前›前›前 | 右转 | 11.865 |
| [r3-43](../../build/sight-tuner-qa/shots/repeat-t076.png) | 可分支走廊 | 进房 | 前›前 | 短廊 | 34.770 |
| [r3-44](../../build/sight-tuner-qa/shots/extra-t097.png) | 监狱 | 进房 | 前›前›前 | 监狱 | 11.049 |
| [r3-45](../../build/sight-tuner-qa/shots/repeat-t107.png) | 右转 | 进房 | 右›前›前›前 | 左转 | 14.937 |
| [r3-46](../../build/sight-tuner-qa/shots/extra-t121.png) | 可分支走廊 | 进房 | 前›前›前›右 | 出口 | 0.864 |
| [r3-47](../../build/sight-tuner-qa/shots/repeat-t040.png) | 左转 | 窥视 | 左 | 十字厅 | 1.734 |
| [r3-48](../../build/sight-tuner-qa/shots/repeat-t053.png) | 左转 | 进房 | 左›前›前›前›前 | 箱子走廊 | 7.129 |
| [r3-49](../../build/sight-tuner-qa/shots/repeat-t087.png) | 监狱 | 进房 | 前›前 | 螺旋梯 | 29.172 |
| [r3-50](../../build/sight-tuner-qa/shots/repeat-t038.png) | 五岔 | 进房 | 前 | 十字厅 | 1.556 |
| [r3-51](../../build/sight-tuner-qa/shots/extra-t034.png) | 十字厅 | 进房 | 右›左下 | 出口 | 1.425 |
| [r3-52](../../build/sight-tuner-qa/shots/repeat-t001.png) | 可分支走廊 | 中轴 1 格 | 左›右上 | 传送门房 | 0.534 |
| [r3-53](../../build/sight-tuner-qa/shots/repeat-t091.png) | 右转 | 进房 | 右›前›前 | 直梯 | 11.543 |
| [r3-54](../../build/sight-tuner-qa/shots/repeat-t068.png) | 五岔 | 进房 | 左下›前 | 图书馆 | 0.378 |
| [r3-55](../../build/sight-tuner-qa/shots/repeat-t098.png) | 左转 | 进房 | 左›前›前›前 | 监狱 | 14.937 |
| [r3-56](../../build/sight-tuner-qa/shots/extra-t020.png) | 可分支走廊 | 进房 | 左›前›前›右 | 出口 | 0.976 |
| [r3-57](../../build/sight-tuner-qa/shots/repeat-t102.png) | 可分支走廊 | 进房 | 前›前 | 左转 | 10.134 |
| [r3-58](../../build/sight-tuner-qa/shots/repeat-t056.png) | 右转 | 进房 | 右›前›前 | 箱子走廊 | 7.750 |
| [r3-59](../../build/sight-tuner-qa/shots/repeat-t078.png) | 可分支走廊 | 进房 | 左›前›前 | 空分支 | 21.301 |
| [r3-60](../../build/sight-tuner-qa/shots/repeat-t048.png) | 箱子走廊 | 进房 | 前›前 | 五岔 | 0.800 |
| [r3-61](../../build/sight-tuner-qa/shots/extra-t062.png) | 监狱 | 进房 | 前›前›前›前›前›前 | 可分支走廊 | 2.079 |
| [r3-62](../../build/sight-tuner-qa/shots/extra-t024.png) | 五岔 | 进房 | 右下›前›右 | 出口 | 1.968 |
| [r3-63](../../build/sight-tuner-qa/shots/repeat-t113.png) | 监狱 | 进房 | 前›前›前 | 右转 | 14.937 |
| [r3-64](../../build/sight-tuner-qa/shots/repeat-t074.png) | 可分支走廊 | 进房 | 前›前 | 短廊 | 37.111 |
