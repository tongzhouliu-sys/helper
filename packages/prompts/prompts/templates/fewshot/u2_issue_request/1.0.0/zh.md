# Few-shot: issue_request (zh)

### Example 1

Input: 雇主速记（zh）："厨房台面还有油渍，按标准再擦一遍"；检索到条目 fkb_0132（台面清洁标准，硬性标准，6月30日已确认理解）；接收方语言 id。

Output:

```json
{
  "draft_id": "d_9f2c",
  "event_type": "issue_request",
  "source_lang": "zh",
  "target_lang": "id",
  "source_text": "Siti，今天厨房台面还有油渍，请按我们确认过的台面标准再擦一遍，谢谢。",
  "target_text": "Siti, meja dapur hari ini masih ada noda minyak. Tolong lap lagi sesuai standar meja yang sudah kita sepakati, terima kasih.",
  "referenced_entries": ["fkb_0132"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: 雇主速记（zh）："明天多打包一份晚餐，女儿朋友要来"；未检索到相关条目；接收方语言 en。

Output:

```json
{
  "draft_id": "d_7a31",
  "event_type": "issue_request",
  "source_lang": "zh",
  "target_lang": "en",
  "source_text": "Maria，明天麻烦多准备一份晚餐打包，我女儿的朋友会来吃饭，谢谢。",
  "target_text": "Maria, could you pack one extra dinner portion tomorrow? My daughter's friend will be joining for dinner, thank you.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: 雇主速记（zh）："又看到宝宝哭的时候没人管，切菜那次太危险了"；检索到条目 fkb_0087（婴儿哭闹优先响应，安全红线，5月12日已确认理解）；接收方语言 tl。

Output:

```json
{
  "draft_id": "d_5e08",
  "event_type": "issue_request",
  "source_lang": "zh",
  "target_lang": "tl",
  "source_text": "Grace，今天宝宝哭的时候你正在切菜，请记得按我们确认过的安全标准，宝宝哭闹时先放下手边工作去查看，谢谢。",
  "target_text": "Grace, kanina umiiyak ang baby habang naghihiwa ka ng gulay. Paalala lang sa napagkasunduan nating safety standard—kapag umiiyak ang baby, unahin muna itong tingnan bago ibalik ang atensyon sa ibang gawain, salamat.",
  "referenced_entries": ["fkb_0087"],
  "level": "safety_redline",
  "confirm_strength": "scenario",
  "tone_flags": ["may_sound_accusatory"],
  "reused_frozen_translation": false
}
```
