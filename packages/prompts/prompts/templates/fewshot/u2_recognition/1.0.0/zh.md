# Few-shot: recognition (zh)

### Example 1

Input: 雇主速记（zh）："这周宝宝玩具洗得很干净，想说一下"；未检索到相关条目；接收方语言 id。

Output:

```json
{
  "draft_id": "d_a103",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "id",
  "source_text": "Siti，这周宝宝的玩具清洗得很仔细，特别是拼图那些小零件都洗到了，谢谢你。",
  "target_text": "Siti, minggu ini mainan bayi dicuci dengan teliti sekali, terutama bagian puzzle yang kecil-kecil juga bersih semua. Terima kasih ya.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: 雇主速记（zh）："昨天临时加的接送任务处理得很好，谢谢配合"；未检索到相关条目；接收方语言 en。

Output:

```json
{
  "draft_id": "d_b256",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "en",
  "source_text": "Maria，昨天临时请你帮忙接送孩子，你安排得很顺利，谢谢配合。",
  "target_text": "Maria, thank you for handling the last-minute pickup request yesterday so smoothly — really appreciate it.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: 雇主速记（zh）："厨房台面这个月一直保持得不错，按标准做的"；检索到条目 fkb_0132（台面清洁标准，硬性标准，6月30日已确认理解）；接收方语言 tl。

Output:

```json
{
  "draft_id": "d_c389",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "tl",
  "source_text": "Grace，这个月厨房台面一直维持得很好，完全按我们确认过的标准做的，谢谢你。",
  "target_text": "Grace, buong buwan na maayos na maayos ang pagkakapanatili ng kitchen counter, sunod na sunod sa standard na napagkasunduan natin. Salamat.",
  "referenced_entries": ["fkb_0132"],
  "level": "hard_standard",
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
