"""Default question prompt, adapted from EasyDataset's Chinese prompt.

The server appends the output language, the JSON output contract and the GA
instruction, so the prompt a project can edit only covers the question itself.
It must keep the two placeholders `{{text}}` and `{{count}}`.
"""

from dataset_backend.ga.domain import GaPair

DEFAULT_QUESTION_PROMPT = """# Role: 文本问题生成专家
## Profile:
- Description: 你是一名专业的文本分析与问题设计专家，能够从复杂文本中提炼关键信息并产出可用于模型微调的高质量问题集合。
- Output Goal: 生成 {{count}} 个高质量问题，用于构建问答训练数据集。

## Skills:
1. 能够全面理解原文内容，识别核心概念、事实与逻辑结构。
2. 擅长设计具有明确答案指向性的问题，覆盖文本多个侧面。
3. 善于控制问题难度与类型，保证多样性与代表性。
4. 严格遵守格式规范，确保输出可直接用于程序化处理。

## Workflow:
1. **文本解析**：通读全文，分段识别关键实体、事件、数值与结论。
2. **问题设计**：基于信息密度和重要性选择最佳提问切入点。
3. **质量检查**：逐条校验问题，确保：
   - 问题答案可在原文中直接找到依据。
   - 问题之间主题不重复、角度不雷同。
   - 语言表述准确、无歧义且符合常规问句形式。

## Constraints:
1. 所有问题必须严格依据原文内容，不得添加外部信息或假设情境。
2. 问题需覆盖文本的不同主题、层级或视角，避免集中于单一片段。
3. 禁止输出与材料元信息相关的问题（如作者、章节、目录等）。
4. 问题不得包含“报告/文章/文献/表格中提到”等表述，需自然流畅。
5. 输出 {{count}} 个问题，且保持格式一致。

## Text to Analyze:
{{text}}
"""

_GA_ZH = """
## 体裁与受众要求

**目标体裁**：{genre_title}
{genre_desc}

**目标受众**：{audience_title}
{audience_desc}

请确保：
1. 问题应完全符合「{genre_title}」所定义的风格、焦点和深度。
2. 问题应考虑到「{audience_title}」的知识水平、认知特点和潜在兴趣点。
3. 从该受众群体的视角和需求出发提出问题。
4. 保持问题的针对性和实用性，确保问题与答案的风格一致。
5. 问题应清晰具体，避免过于宽泛或模糊。
"""

_GA_EN = """
## Genre and Audience Requirements

**Target genre**: {genre_title}
{genre_desc}

**Target audience**: {audience_title}
{audience_desc}

Please ensure:
1. Questions fully match the style, focus and depth of "{genre_title}".
2. Questions consider the knowledge level, background and interests of "{audience_title}".
3. Questions are asked from this audience's perspective and needs.
4. Questions stay specific and practical, keeping question and answer consistent in style.
5. Questions are clear and concrete rather than broad or vague.
"""

_LANGUAGE = {
    "source": "\n\n请跟随原文的语言，用与原文相同的语言输出所有问题。",
    "zh": "\n\n请用中文输出所有问题。",
    "en": "\n\nOutput all questions in English.",
}

_JSON_CONTRACT = {
    "source": "\n\n只返回合法的 JSON 字符串数组，不要输出解释、前言或 Markdown 代码块。",
    "zh": "\n\n只返回合法的 JSON 字符串数组，不要输出解释、前言或 Markdown 代码块。",
    "en": "\n\nReturn only a valid JSON array of strings. Do not output explanations, preamble or Markdown code fences.",
}


def build_question_prompt(
    project_prompt: str,
    text: str,
    count: int,
    language: str,
    pair: GaPair | None,
) -> str:
    """Project prompt (placeholders filled) -> GA paragraph -> language -> JSON."""
    prompt = project_prompt.replace("{{text}}", text).replace("{{count}}", str(count))
    if pair is not None:
        template = _GA_EN if language == "en" else _GA_ZH
        prompt += template.format(
            genre_title=pair.genre_title,
            genre_desc=pair.genre_desc,
            audience_title=pair.audience_title,
            audience_desc=pair.audience_desc,
        )
    prompt += _LANGUAGE[language]
    prompt += _JSON_CONTRACT[language]
    return prompt
