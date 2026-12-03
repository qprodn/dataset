# 文献 metadata 写在训练字段旁边

Alpaca 和 ShareGPT 的核心字段保持 Easy Dataset 的形状。导出记录里的 `metadata` 是文献当前的 metadata 和文本块自己的 metadata 合并的，同名的键用文本块的；各产物的字段清单决定写哪些键。领域标签只在 SFT 和偏好上可选，字段名是 `domain_label`。评测题自己的标签仍叫 `tags`。

核心字段若改掉，现成的 Alpaca、ShareGPT 训练脚本就读不到问题、答案和偏好对。文本块的值说的是这一块，比说的是整篇文献的更具体，所以同名时覆盖文献的。预训练的块不写入项目，没有文本块 metadata，记录里只有文献的。
