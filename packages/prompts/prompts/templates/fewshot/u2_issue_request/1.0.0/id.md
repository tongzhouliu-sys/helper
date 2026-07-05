# Few-shot: issue_request (id)

### Example 1 (F2: helper-initiated, Indonesian → Chinese)

Input: Helper shorthand (id, ASR-transcribed and self-confirmed): "susu bayi hampir habis, cukup untuk dua hari lagi, perlu dibeli"; no matching entry retrieved; recipient language zh.

Output:

```json
{
  "draft_id": "d_id01",
  "event_type": "issue_request",
  "source_lang": "id",
  "target_lang": "zh",
  "source_text": "Permisi, sekadar mengingatkan — susu bayi hampir habis, kira-kira cukup untuk dua hari lagi. Mohon diatur pembeliannya, terima kasih.",
  "target_text": "您好，提醒一下，宝宝的奶粉快用完了，大概只够两天，麻烦您安排购买，谢谢。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Helper shorthand (id): "keran di dapur rusak, airnya bocor terus"; no matching entry; recipient language zh.

Output:

```json
{
  "draft_id": "d_id02",
  "event_type": "issue_request",
  "source_lang": "id",
  "target_lang": "zh",
  "source_text": "Permisi, keran di dapur rusak dan airnya terus bocor. Bagaimana sebaiknya saya menanganinya?",
  "target_text": "您好，厨房的水龙头坏了，一直在漏水。请问您希望怎么处理？",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
