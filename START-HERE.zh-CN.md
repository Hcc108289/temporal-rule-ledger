# 先体验｜Temporal Rule Ledger
解压，进 `temporal-rule-ledger/`，用 Python 3.12 或 3.13 运行 `python -B examples/demo.py ALEXANDRIA_DEMO`，打开 `ALEXANDRIA_DEMO/00-start.html`。两门虚构课程有同名规则；看同一个生效日期，在当时的账、撤回后的当前账和更正后如何呈现，再核对哪两条依赖结论被刷新。
[中文快速开始](QUICKSTART.zh-CN.md) · [本地命令及契约](COMMANDS.md) · [比较边界](COMPARISON.md) · [MIT 许可证](LICENSE)

源码可直接跑。也可用 `python -B tools/portable.py build . Alexandria.pyz` 构建本地便携包，再用 `python -B tools/portable.py install Alexandria.pyz 构建输出的完整SHA256 新安装目录` 复制安装。不会联网、改 PATH 或覆盖旧安装。撤回不等于擦除；快照含旧历史，不加入拟公开源码。私有预发行候选，未发布。
