# Few-shot: clarification (zh)

### Example 1

Input: 雇员速记（zh，由 ASR 转写后本人确认）："熨这件衣服应该用哪个温度档？"；未检索到相关条目；接收方语言 zh（问题直接发给雇主，无需翻译差异，但仍走同一流程）。

Output:

```json
{
  "draft_id": "d_g701",
  "event_type": "clarification",
  "source_lang": "zh",
  "target_lang": "zh",
  "source_text": "这件真丝衬衫应该用哪个温度档熨烫？怕烫坏。",
  "target_text": "这件真丝衬衫应该用哪个温度档熨烫？怕烫坏。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: 雇员速记（zh）："上次说宝宝奶粉冲泡水温要低一点，具体是多少度？"；检索到条目 fkb_0095（奶粉冲泡水温标准，硬性标准，未在本雇员确认理解记录）；接收方语言 en。

Output:

```json
{
  "draft_id": "d_h824",
  "event_type": "clarification",
  "source_lang": "zh",
  "target_lang": "en",
  "source_text": "上次提到宝宝奶粉冲泡的水温要低一点，请问具体是多少度？想确认清楚按标准来做。",
  "target_text": "You mentioned last time that the water for the baby's formula should be a bit cooler — could you confirm the exact temperature? Want to make sure I follow the standard correctly.",
  "referenced_entries": ["fkb_0095"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: 雇主速记（zh）："回答一下为什么昨天洗碗用了普通洗洁精而不是无香型的"；检索到条目 fkb_0060（无香型洗洁精标准，家庭偏好，已确认理解）；接收方语言 tl。此澄清解决了此前反复出现的疑问，可能值得日后沉淀。

Output:

```json
{
  "draft_id": "d_i947",
  "event_type": "clarification",
  "source_lang": "zh",
  "target_lang": "tl",
  "source_text": "昨天无香型洗洁精刚好用完了，所以临时换成了普通的，今天已经补货，之后会按标准用无香型的。",
  "target_text": "Naubos po kasi kahapon yung unscented dishwashing liquid kaya pansamantala akong gumamit ng regular. Nakabili na po ako ngayong araw, kaya babalik na po sa unscented gaya ng standard natin.",
  "referenced_entries": ["fkb_0060"],
  "level": "preference",
  "confirm_strength": "option",
  "tone_flags": ["possible_sediment_candidate"],
  "reused_frozen_translation": false
}
```
