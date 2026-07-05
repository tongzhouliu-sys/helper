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

### Example 2（F2：雇员发起）

Input: 雇员速记（zh，由 ASR 转写后本人确认）："想说一下，谢谢您昨天特意为我准备的生日蛋糕，很感动"；未检索到相关条目；接收方语言 en。

Output:

```json
{
  "draft_id": "d_g791",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "en",
  "source_text": "想跟您说声谢谢，昨天特意为我准备的生日蛋糕，真的让我很感动。",
  "target_text": "Just wanted to say thank you for the birthday cake yesterday — it really meant a lot to me.",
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
