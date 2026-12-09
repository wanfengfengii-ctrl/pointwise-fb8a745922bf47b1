# 压力校准站的整卷复核

现有 Python 接口 pressreplay.inspect(chunks, head_factory) 验封后从复位态连续执行全卷，返回按指令窗排列的 (样值元组, 峰峰值) 元组。坏卷返回 None。workbench.py 提供合成设备、源卷和参照读数，原整卷读数接口继续可用。

## 离线复核

`pressreplay.pack(chunks, head_factory)` 单遍收每片不超过 4096B 的 bytes，复用源卷校验（坏魔数、非法窗数、截断、尾随或错 CRC 一律返回 None），通过后只经读头接口制卡并返回成品 bytes；坏卷不影响同进程下一张好卷。`pressreplay.replay(read, window, head_factory)` 仅凭卡、用新开的同档读头冷开重放指定原指令窗，返回 `(i16 样值元组, 峰峰值)`，空窗为 `((), None)`；窗号从 0 起，非整数或越界抛 `ValueError`。

### 公开成品格式（小端）

| 区段 | 大小 | 含义 |
| --- | --- | --- |
| magic | 4B | 固定 `b"PRC1"` |
| count | u16 | 指令窗数 1–64 |
| program | count×256B | 原指令逐字节留存 |
| index | count×u16 | 每窗的检查点序号；`0xFFFF` 表示从程序零位（复位态）冷开 |
| table | 每条 2B+128B | 检查点记录，按窗位升序：u16 窗位 + `export_state()` 的 128B 状态 |
| checksum | u32 | 覆盖此前全部字节的 `zlib.crc32` |

检查点只落在无待吐样点的窗界（`restore_state` 会清掉待吐槽）；待吐状态仅由公开操作码 253/251（武装）与 252/254（解除）推断，设备状态本身全部经读头接口产生和消费。冷开恢复最近的检查点并重跑准备窗，但丢弃准备窗的吐出——吐样操作码不改设备状态（255/250 仅读状态，254 仅清待吐槽），故目标窗状态与忠实执行一致，只报告目标窗自身的样点。每窗检查点至多回看两个窗，冷开含准备的执行不超过 768 指令字节、向 `read` 请求不超过 993 成品字节；额定 64 窗成品不超过 20KiB。

## 外部调用

head_factory() 返回从复位态开始的读头。step(byte) 接收 0–255 的整数，返回空元组或一个 i16 样值的元组。export_state() 返回 128 字节。restore_state(token) 返回布尔值，接受导入的状态也可能遗漏待吐的样点。制卡和冷开使用同档工厂，设备内部属于档位实现。read(offset,n) 按成品从零开始的字节偏移精确返回 n 字节。

额度负载用 workbench.rated_program(seed) 生成 64 个原指令窗，seed 为整数，制卡和冷读均用 Head(seed % 4) 档，frame(program) 给出源卷。验收使用确定性的合成数据。小卷 small_program() 以 Head(1) 连续执行时，第 0 窗无出样，第 1 窗返回 ((-32768, 32767), 65535)。CRC 采用 Python zlib.crc32 的普通 CRC32。

## 仓库根目录运行约定

.pointwise-runtime.json 登记 version=1 和 kind=cli，setup 是准备命令的参数数组列表，verify 和 demo 各是一组命令参数。现有入口运行整卷回归及在台复核。完成离线交付时，verify 核验原整卷及离线结果，核验不符以非零退出。demo 实际拒收 CRC 错卷，随后接收好卷并由新读头冷读，打印实测结果。offline_trial.py 提供基于公开接口的 verify 和 demo 场景。
