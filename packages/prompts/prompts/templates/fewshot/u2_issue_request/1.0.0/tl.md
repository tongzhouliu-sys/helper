# Few-shot: issue_request (tl)

### Example 1 (F2: helper-initiated, Tagalog → Chinese)

Input: Helper shorthand (tl, ASR-transcribed and self-confirmed): "malapit nang maubos ang gatas ng baby, dalawang araw na lang, kailangan bumili"; no matching entry retrieved; recipient language zh.

Output:

```json
{
  "draft_id": "d_tl01",
  "event_type": "issue_request",
  "source_lang": "tl",
  "target_lang": "zh",
  "source_text": "Ma'am/Sir, paalala lang po — malapit nang maubos ang gatas ng baby, sapat na lang po para sa dalawang araw. Maaari po bang ipaayos ang pagbili?",
  "target_text": "您好，提醒一下，宝宝的奶粉快用完了，大概只够两天，麻烦您安排购买，谢谢。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Helper shorthand (tl): "sira po yung gripo sa kusina, tumutulo"; no matching entry; recipient language zh.

Output:

```json
{
  "draft_id": "d_tl02",
  "event_type": "issue_request",
  "source_lang": "tl",
  "target_lang": "zh",
  "source_text": "Ma'am/Sir, sira po ang gripo sa kusina, patuloy na tumutulo ang tubig. Ano po ang gusto ninyong gawin?",
  "target_text": "您好，厨房的水龙头坏了，一直在漏水。请问您希望怎么处理？",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
