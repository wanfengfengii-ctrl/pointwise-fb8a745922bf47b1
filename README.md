# 压力校准站的整卷复核

现有 Python 接口 pressreplay.inspect(chunks, head_factory) 验封后从复位态连续执行全卷，返回按指令窗排列的 (样值元组, 峰峰值) 元组。坏卷返回 None。workbench.py 提供合成设备、源卷和参照读数，原整卷读数接口继续可用。

## 外部调用

head_factory() 返回从复位态开始的读头。step(byte) 接收 0–255 的整数，返回空元组或一个 i16 样值的元组。export_state() 返回 128 字节。restore_state(token) 返回布尔值，接受导入的状态也可能遗漏待吐的样点。制卡和冷开使用同档工厂，设备内部属于档位实现。read(offset,n) 按成品从零开始的字节偏移精确返回 n 字节。

额度负载用 workbench.rated_program(seed) 生成 64 个原指令窗，seed 为整数，制卡和冷读均用 Head(seed % 4) 档，frame(program) 给出源卷。验收使用确定性的合成数据。小卷 small_program() 以 Head(1) 连续执行时，第 0 窗无出样，第 1 窗返回 ((-32768, 32767), 65535)。CRC 采用 Python zlib.crc32 的普通 CRC32。

## 仓库根目录运行约定

.pointwise-runtime.json 登记 version=1 和 kind=cli，setup 是准备命令的参数数组列表，verify 和 demo 各是一组命令参数。现有入口运行整卷回归及在台复核。完成离线交付时，verify 核验原整卷及离线结果，核验不符以非零退出。demo 实际拒收 CRC 错卷，随后接收好卷并由新读头冷读，打印实测结果。offline_trial.py 提供基于公开接口的 verify 和 demo 场景。
