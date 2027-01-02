# Astra 同源版本的远视观测迁移

适用于 Eye Inside Next 的 `astra-persistent-v58` 和沿用其布局预测器的版本。游戏和 Python 共用这一核心。[原始提交](../submissions/astra-persistent/v58/submission/)和 [SHA-256 清单](../submissions/astra-persistent/v58/SHA256SUMS) 保持不变。实现见 [port.patch](../adapters/astra-far/port.patch) 和 [deferred.hpp](../adapters/astra-far/deferred.hpp)。

## 升级时先做三件事

1. 按[核心注册指南](adding-a-core.md)归档新版本并创建独立 ID。对比新旧 `submission.hpp` 的 mixin、两轮上下文和参数。若仍沿用 v58 结构，在新核心的 `core.toml` 里添加 `overlay = "../astra-far"`。保留该版本自己的 `submission` 和 `settings` 路径。
2. 从 Next 根目录执行下面的命令，把第一行换成新 ID。需要 Git、构建用的 Python 和 C++23 编译器。
3. 对照下文逐项审查新版本。补丁能应用只能说明上下文匹配。尤其要查新增的硬剪枝、按节点编号索引的数组，以及任何读取房间坐标的新特征。

```powershell
$id = "astra-persistent-v58"
python tools/build.py --all
python tools/check_astra_far.py $id --replay
$env:EYE_INSIDE_ASTRA_TEST_CORE = $id
python tools/test.py
Remove-Item Env:EYE_INSIDE_ASTRA_TEST_CORE
python tools/test_java.py
python tests/integration_cores.py
```

[验证工具](../tools/check_astra_far.py)从临时副本编译 C++ 检查。`--replay` 还会运行 `tools/check_core.py`，确认本地安装的二进制与源码匹配，再重放历史样本。环境变量只切换 [Astra 远视回归测试](../tests/test_astra_far.py)的目标。若新版本改了设置名或试跑条件，先对齐测试中的参数和轮数断言。保留观测映射、合法粒子和权重检查。

### 补丁冲突时

为有分歧的版本新建目录，例如 `adapters/astra-far-v59/`，复制需要的新增头文件，把新核心的 `overlay` 指到该目录。不要改动 v58 共用的补丁或重算原版清单来绕过检查。下面以 v59 为例，在临时副本中定位冲突。

```powershell
$src = (Resolve-Path "submissions/astra-persistent/v59/submission").Path
$patch = (Resolve-Path "adapters/astra-far/port.patch").Path
$work = Join-Path ([IO.Path]::GetTempPath()) ("astra-" + [guid]::NewGuid())
Copy-Item -LiteralPath $src -Destination $work -Recurse
git -C $work -c core.autocrlf=input apply --no-index --reject $patch
Get-ChildItem -LiteralPath $work -Recurse -Filter "*.rej"
```

按下表把冲突块移植到 `$work`。只对原有头文件生成差异，新增的独立头文件直接放在新 overlay 顶层。下面的示例用 LF 输出，遇到已有目标文件会停止。若还要更改嵌套文件或其他扩展名，相应扩大遍历范围。

```powershell
@'
from difflib import unified_diff
from pathlib import Path
import sys

src, work, dest = map(Path, sys.argv[1:])
dest.parent.mkdir(parents=True, exist_ok=True)
with dest.open("x", encoding="utf-8", newline="\n") as patch:
    for p in sorted(src.glob("*.hpp")):
        before = p.read_text(encoding="utf-8").splitlines(True)
        after = (work / p.name).read_text(encoding="utf-8").splitlines(True)
        patch.writelines(unified_diff(before, after, "a/" + p.name, "b/" + p.name))
'@ | python - $src $work adapters/astra-far-v59/port.patch
```

[构建器](../tools/build.py)核对原版清单，将源文件复制到临时目录，在 `submission/` 内执行 `git -c core.autocrlf=input apply --no-index`，再复制额外的头文件。该命令只在临时副本里统一补丁涉及的文本换行，兼容原版 `reach.hpp` 中混用的 CRLF 和 LF。已有同名文件会导致构建失败。缓存键包含整个 overlay。游戏包内带的是应用修改后的文件和原始数据资源，玩家无需安装 Git。[安装检查](../tools/check_core.py)从原版重新生成一份副本，逐文件核对安装结果。

## 为什么一个全未知的孩子会拖垮采样

以世界种子 1、区块 `(-23, 15)` 为例，使用默认远视设置，连续 10 次选择 `get_actions()[0]`。这时有 23 个观测节点。

```text
节点 9     房型候选为结果 3 至 10，所有候选都会尝试生成 0 号孩子
  └─ 节点 11    16 种结果的似然全为 1，包括生成失败 NONE

同一棵树的节点 14 和 15    已知是短走廊，长度仍可为 1、2、3 格
```

假如粒子把 9 选成左转，11 的连接点在左侧。选成直行走廊，连接点就在前方。两种情况下 11 的似然都是 1。原始 v58 在 [Layout::build](../submissions/astra-persistent/v58/submission/layout.hpp) 发现 11 缺少唯一坐标后提前返回。整棵树的布局预测随之停用，其他分支也失去了对碰撞和展开时机的引导。短走廊必须遇到合适的阻挡物，盲抽很难同时满足这些条件。原始似然仍在生效，有限粒子却可能全部死亡。

只跳过 11 会漏掉同类节点已知的事实。世界 9 的第 2 步中，节点 4 的房型未知，孩子 8 已确定是图书馆。图书馆最多两座，8 需要提前占一个名额。若初始化时漏计，实际生成时再从无符号 0 减 1，就会得到 255，合法的第二座图书馆会被挡住。

## 同源实现要保留的约束

| 检查位置 | 必须保持的行为 |
| --- | --- |
| `layout.hpp` 的 `Survey`、`Layout::build` | 为全部节点建立父子边、槽位顺序、深度、候选集合、任务和配额。坐标不确定只影响空间索引。保留原编号和原始似然。起点和强制生成的第一间五岔不占普通生成配额。 |
| `Slot`、`Choice` | 区分 16 个观测结果、真实房型枚举和生成尝试顺序。用结果编号筛候选。0–2 是不同长度的短走廊，12 和 13 共用图书馆名额，14 是传送门房间，15 是 NONE。允许普通房间、短走廊和 NONE 混合。 |
| `layout.hpp` 的静态碰撞 | 仅把位置已知且必然占有的体积加入硬约束。普通房型确定时用实际包围盒，图书馆高度不确定时用矮图书馆，普通房型候选间只取共同的入口 5×5×5。允许 NONE 或短走廊的节点不能按普通房间预占空间。 |
| `guide.hpp` 的生成和展开钩子 | 每个被观测的生成尝试结算一次。先释放本节点的预留，再考虑其他节点的需要。最后一个任务刚开始展开时，它的孩子仍可能需要名额。检查连续同房型限制前，先看更早的未观测出口能否改变 `lastPlaced`。 |
| `deferred.hpp` 的 `bind`、`mark`、`release` | 粒子选定父房后，从它的真实方向、深度和包围盒推导孩子。沿确定房型继续，到下一个歧义点再等待。按生成顺序回放已有碰撞，以后每新增房间增量更新。重采样副本只共享只读几何，各自维护待办列表和碰撞状态。 |
| `routes.hpp`、`deep.hpp`、`remote.hpp`、`reach.hpp`、`joint.hpp` | 只从已定位的节点预计算路线。短走廊取第一个阻挡物决定的长度，检查是否在可行集合内。查询 `reach.dat` 时合并所有可行长度。无法预先定位的目标使用粒子内的实际碰撞历史。 |
| `deadline.hpp`、`arrival.hpp`、特征提取、试跑和拟合 | 所有按观测 ID 寻址的状态随树大小分配，包括位图、位置、掩码、试跑统计和重采样副本。空间特征不能读取未定位节点的默认原点。保留按生成深度索引的概率表，另查所有按节点数和待展开数分配的缓冲区。 |

### 判断哪些条件能把概率置零

- 先看[观测契约](../bench/sampler/observation/Observation.hpp)。`ch = -1` 表示没有这个孩子的观测。显式 NONE 表示确实尝试过生成，结果为空。未知父房型下只允许各候选共同保证尝试的槽位。父节点支路尝试的概率与子节点生成结果的概率分别计算。
- [ObservationConditioned](../bench/sampler/IS/ObservationConditioned.hpp)使用完整的方向、结果和支路似然。全为正的叶节点可以省去预留几何，仍要保留其编号、映射和似然。将 16 个 1 全改成 0.25，在关闭中途重采样并固定随机数时，`log_mass` 应精确变化 `log(0.25)`。
- 只有证明所有后续生成都无法满足观测时才能硬剪枝，例如名额确定不足、空间必然冲突。动态几何预测冲突只将候选权重乘以 0.01。预测某条路线难以成功时仍保留正权重。所有提议由 [ImportanceSampler](../bench/sampler/IS/ImportanceSampler.hpp) 的 `continueWithProposal` 统一校正，不能把预测分数再乘进观测似然。
- 未知房型链沿用生成器的深度限制。共享的路线搜索仍有自己的计算预算。v58 的学习参数和 `reach.dat` 沿用原版。适配没有引入门型或高度的新似然字段，远视环境先把已识别的信息转换为现有观测。缺少起点方向等非标准输入仍沿用原版的无布局引导路径。

## 如何验收

[原生检查](../tests/astra_far.cpp)直接比较生成器与预测器。100 座要塞共核对 14,853 个子房间，覆盖所有可展开普通房型的四个朝向。另按生成顺序验证了 12 次延迟定位、碰撞历史和复制后独立释放，检查了观测任务数及名额，并启用 Bench 的决策权重和提议全灭检查。这项检查可以发现忽略某次全灭后仍存活的粒子，无法证明每一个单独被剪掉的候选都不可能。

Python 测试检查每个返回粒子的房型、支路、父子关系和权重归一化。世界 2、34、172、66 覆盖两层未知房间后分别接可分支走廊、五岔、图书馆和传送门。世界 13 的同一个末端先保留普通房间、三种短走廊及 NONE，再分别收窄成仅 NONE、仅 1 或 3 格的短走廊，检查候选和原始编号。世界 0 用关闭终点的自由探索覆盖 131 和 263 个节点。另将深度 3 的房间强制改成传送门，必须返回负无穷和空后验。

下表是 Windows x64 上的固定样本回放。归零指 `log_mass = -inf`。存活祖先数取 `unique_ancestors` 的中位数，衡量重采样后还保留了多少不同来源。

| 输入与预算 | 原始 v58 归零 | 迁移后归零 | 迁移后存活祖先中位数 |
| --- | ---: | ---: | ---: |
| 世界 1 第 10 步，5,500 粒子，12 线程，20 个种子 | 20/20 | 0/20 | 989.5 |
| 87 份原版曾归零的观测，300 粒子，2 线程，每份固定种子 42 | 87/87 | 0/87 | 168 |

20 次的采样种子依次为 42 和 `random.Random(42)` 连续给出的 19 个 64 位数。87 份记录来自旧版筛出的失败样本，工具内保存了世界种子、动作数和整批观测的校验值。这批记录早于死胡同类别识别和左右转双眼点。回放时直接读取 `tools/fixtures/astra_far_legacy.json.gz` 并核对原始观测校验值，使每次采样的输入保持一致。这个集合只能验证历史故障，不能据此推算总体失败率。即使观测合法，有限粒子的采样仍有可能归零。
