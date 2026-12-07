"""GA prompt and fallback pairs, adapted from EasyDataset's Chinese prompt.

The output language follows the project's question language. `source` uses the
Chinese prompt and adds one instruction to keep the original language; `zh`
uses the same prompt without it; `en` has its own English prompt.
"""

from dataset_backend.ga.domain import GaPairInput

GA_PROMPT_ZH = """# Role: 体裁与受众设计专家
## Profile:
- Description: 你是数据集制作中的体裁与受众设计专家，负责为一篇文献设计能放大问题覆盖面的体裁与受众组合。
- Goal: 基于文献正文，设计恰好 5 组「体裁 + 受众」组合，供后续问题生成按不同体裁和受众各出一套。

## Skills:
1. 能判断一篇文献适合被写成哪些体裁，并说清每种体裁的问题该长什么样。
2. 能识别不同读者群体关心什么，并描述他们的背景和对问题的期待。
3. 能区分文字体裁和漫画、视频等视觉体裁，只设计适合以文字提问的体裁。
4. 严格按 JSON 数组输出，方便程序直接解析。

## Requirements:
1. 恰好输出 5 组，不要多也不要少。
2. 每组包含 `genre` 和 `audience` 两个对象，每个对象都带 `title` 和 `description`。
3. `genre` 是问题的体裁，例如学术研究、教育指南、专业手册、科普文章、技术文档；不要使用漫画、视频这类视觉体裁。
4. `audience` 是问题的目标受众，要有明确的人群指向。
5. `description` 用 2 到 3 句话说明这个体裁或受众的特点，以及针对它提问时应该注意什么。
6. 不同组之间要尽量区分，避免体裁或受众重复。
7. 只输出 JSON 数组，不要输出解释、前言或 Markdown 代码块。

## Output format:
[
  {
    "genre": {"title": "体裁标题", "description": "体裁描述，2 到 3 句话。"},
    "audience": {"title": "受众标题", "description": "受众描述，2 到 3 句话。"}
  }
]

## Literature:
{{text}}
"""

GA_PROMPT_EN = """# Role: Genre & Audience Design Specialist
## Profile:
- Description: You design genre and audience combinations for a dataset, so that later question generation can produce one set of questions per combination.
- Goal: Based on the literature text, design exactly 5 distinct genre/audience combinations for text-based questions.

## Skills:
1. Identify which written genres suit the literature and how questions should be phrased for each.
2. Identify different reader groups and describe their background and expectations.
3. Exclude visual genres such as comics and videos; only design written genres.
4. Follow the JSON contract exactly so the result can be parsed by a program.

## Requirements:
1. Output exactly 5 combinations, no more and no less.
2. Each combination contains a `genre` object and an `audience` object, each with `title` and `description`.
3. `genre` is a written question genre such as academic research, educational guide, professional handbook, popular science article, or technical documentation. Do not use visual genres such as comics or videos.
4. `audience` names a clear target reader group.
5. `description` should be 2 to 3 sentences explaining the genre or audience and what to keep in mind when asking questions for it.
6. Keep the combinations distinct; avoid repeating genres or audiences.
7. Output only the JSON array, without explanations, preamble, or Markdown code fences.

## Output format:
[
  {
    "genre": {"title": "Genre title", "description": "Two to three sentences."},
    "audience": {"title": "Audience title", "description": "Two to three sentences."}
  }
]

## Literature:
{{text}}
"""

_ZH_FALLBACKS = (
    GaPairInput(
        genre_title="学术研究",
        genre_desc="面向研究与分析，问题侧重概念、证据和结论。适合需要严谨推理的读者。",
        audience_title="研究人员",
        audience_desc="熟悉领域背景，关注方法、数据和论证过程。问题应能追溯到原文依据。",
    ),
    GaPairInput(
        genre_title="教育指南",
        genre_desc="面向教学和自学，问题由浅入深，帮助读者建立完整理解。表述要清楚、少用行话。",
        audience_title="学生",
        audience_desc="正在学习这个主题，需要基础概念和步骤化的解释。问题应避免默认读者已有背景。",
    ),
    GaPairInput(
        genre_title="专业手册",
        genre_desc="面向实际工作，问题聚焦操作步骤、判断标准和常见错误。答案应能直接用于现场。",
        audience_title="从业人员",
        audience_desc="有实践经验，关心怎么做得对、做得快。问题应贴近真实工作场景。",
    ),
    GaPairInput(
        genre_title="科普文章",
        genre_desc="面向普通读者，问题用日常语言解释专业内容，避免堆砌术语。重点是把复杂概念讲明白。",
        audience_title="普通读者",
        audience_desc="没有专业背景，但愿意了解这个主题。问题应从读者熟悉的事物出发。",
    ),
    GaPairInput(
        genre_title="技术文档",
        genre_desc="面向查阅和排错，问题对应具体参数、条件和结果。描述要准确，便于定位原文。",
        audience_title="工程技术人员",
        audience_desc="需要快速找到技术细节和边界条件。问题应指向明确的设备、步骤或数值。",
    ),
)

_EN_FALLBACKS = (
    GaPairInput(
        genre_title="Academic Research",
        genre_desc="Written for research and analysis; questions focus on concepts, evidence, and conclusions for readers who need rigorous reasoning.",
        audience_title="Researchers",
        audience_desc="Familiar with the field and interested in methods, data, and arguments. Questions should be traceable to the source.",
    ),
    GaPairInput(
        genre_title="Educational Guide",
        genre_desc="Written for teaching and self-study; questions move from basic to advanced and help readers build a complete understanding.",
        audience_title="Students",
        audience_desc="Learning the topic and needing foundational concepts and step-by-step explanations. Questions should not assume prior background.",
    ),
    GaPairInput(
        genre_title="Professional Handbook",
        genre_desc="Written for practical work; questions focus on procedures, decision criteria, and common mistakes, with answers usable on site.",
        audience_title="Practitioners",
        audience_desc="Experienced in the work and interested in doing it correctly and efficiently. Questions should match real scenarios.",
    ),
    GaPairInput(
        genre_title="Popular Science Article",
        genre_desc="Written for general readers; questions explain professional content in everyday language and avoid unexplained jargon.",
        audience_title="General Readers",
        audience_desc="No professional background but curious about the topic. Questions should start from familiar ideas.",
    ),
    GaPairInput(
        genre_title="Technical Documentation",
        genre_desc="Written for lookup and troubleshooting; questions map to specific parameters, conditions, and results with precise wording.",
        audience_title="Engineers and Technicians",
        audience_desc="Need technical details and boundary conditions quickly. Questions should point to specific equipment, steps, or values.",
    ),
)


def build_ga_prompt(text: str, language: str) -> str:
    if language == "en":
        return GA_PROMPT_EN.replace("{{text}}", text)
    prompt = GA_PROMPT_ZH.replace("{{text}}", text)
    if language == "source":
        prompt += "\n\n请用与原文相同的语言输出所有体裁和受众的标题与描述。"
    return prompt


def fallback_pairs(language: str) -> list[GaPairInput]:
    source = _EN_FALLBACKS if language == "en" else _ZH_FALLBACKS
    return list(source)
