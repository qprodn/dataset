# 文献属性写在训练字段旁边

Alpaca 和 ShareGPT 的核心字段保持 Easy Dataset 的形状。文献标签和文献 metadata 由各产物的字段清单决定，导出为同级的 `source_tags` 和 `metadata`。领域标签只在 SFT 和偏好上可选，字段名是 `domain_label`。评测题自己的标签仍叫 `tags`，和文献标签分开。

文献标签若也叫 `tags`，会和评测题上的人工标签混成一个字段。核心字段若改掉，现成的 Alpaca、ShareGPT 训练脚本就读不到问题、答案和偏好对。
