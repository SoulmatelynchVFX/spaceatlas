# SpaceAtlas JSON 报告字段规范

本文适用于 `python -m storage_inspector` 输出的单份 JSON 文档。当前 `schema_version` 为整数 `1`；它标识报告结构，与软件版本无关。JSON 使用双空格缩进，非 ASCII 字符可写为 Unicode 转义，解析后的字符串值不变。对象键顺序不属于契约。

## 版本与兼容

- 先检查顶层 `schema_version` 和 `report_type`，再读取相应字段。版本作用于所有内层对象，内层没有独立版本。
- 无 `schema_version` 的历史报告属于未版本化格式，不自动认定为版本 1；旧报告仍可按旧约定人工查看。本工具没有报告导入或自动迁移功能。
- 同一版本允许新增字段；读取方应忽略不认识的字段。删除/改名字段、改变字段类型或既有语义需要提升整数版本。遇到未知版本或报告类型，应提示不支持而非假定兼容。枚举说明中列出的是版本 1 的当前取值，读取方应保留未知值并提示，不将其当作成功状态。
- 版本 1 首次增加顶层版本/类型字段；之后增补扫描对象的 `logical_mib` 展示字段，原字段位置、值的含义和退出码保持原样。严格拒绝额外字段的旧读取方需要更新。
- 字段总是存在，除非明确标为“可选”。空数组表示没有条目；`null` 表示未开始扫描等特定状态，不能当作零占用。空汇总列表也可能因为未启用相应选项，不能据此推断目录为空。
- 字节数和计数是非负整数；接收方须保留整数精度，尤其是使用 JavaScript 等数字类型的客户端。`note`、错误消息是面向人的说明，措辞不作为稳定机器接口。

## 公共顶层字段

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `schema_version` | integer | 当前为 `1`。 |
| `report_type` | string | `path_scan`、`application_inventory` 或 `application_scan`。 |
| `partial` | boolean | 当前报告存在已知缺口；各报告类型的判定见下文。 |
| `note` | string | 当前统计范围与限制说明。 |

`--path` 输出公共字段与“扫描对象”的字段（`partial` 只出现一次）。`--list-apps` 输出公共字段与“应用清单字段”。`--app` 输出公共字段与“单应用字段”。

## 扫描对象

用于 `path_scan` 的顶层以及 `application_scan.scan`。`path` 是显式目标经绝对路径规范化后的路径；不通过解析链接扩大目标。

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `path` | string | 扫描目标绝对路径，可为目录或单文件。 |
| `logical_bytes` | integer | 已计入普通文件的逻辑字节数，硬链接去重；不代表磁盘分配量或可清理容量。 |
| `logical_mib` | string | 同一 logical_bytes 换算为 MiB 的展示值，固定三位小数、四舍五入；精确计算仍使用 logical_bytes。 |
| `file_count` | integer | 已计入且去重后的普通文件数，零字节文件也计数。 |
| `max_entries` | integer 或 null | 实际访问路径条目上限；正整数，默认 null 不限制。 |
| `entries_visited` | integer | 已开始处理的路径条目数，含显式根及枚举到的目录、过滤项、硬链接别名、跳过项和元数据失败项；在 lstat 前计数，不估算未展开后代。 |
| `verification` | object 或 null | 默认 null；--verify 的二次计数状态，见“二次计数核验”。 |
| `skipped` | integer | 遇到的链接、离线/召回属性项或特殊文件数；不估算其后代数量。 |
| `duplicates` | integer | 因文件身份重复而未再次计入的普通文件条目数。 |
| `error_count` | integer | 扫描读取错误总数，不受明细上限影响。 |
| `errors` | array of object | 前 max_error_details 条扫描错误，默认最多 100 条，结构见“扫描错误”；数组长度可能小于总数。 |
| `max_error_details` | integer | 扫描错误明细保留上限，默认 100，非负整数；0 不保留明细。 |
| `error_details_omitted` | integer | 未保留的扫描错误明细数，始终等于 error_count - len(errors)。 |
| `stop_reason` | string or null | `max_files`、`max_entries`、`max_seconds`、`interrupted`；没有提前停止则为 `null`。 |
| `max_depth` | integer or null | 用户指定的非负深度上限；根目标深度 0，null 表示无限制。 |
| `depth_limited_directories` | integer | 因深度达到上限而未打开的普通目录数，包括可能的根目录；不估算其中的文件数/字节数。 |
| `min_size` | integer or null | 规范化后的最小逻辑字节阈值，等于阈值计入；null 表示未指定，0 不过滤零字节文件。 |
| `size_filtered_files` | integer | 已观测、硬链接去重后因小于阈值而未计入的普通文件数。 |
| `size_filtered_bytes` | integer | 上述被过滤文件的逻辑字节数，不包含未访问、跳过、错误或重复项；不是可清理容量。 |
| `include_ext` | array of string | 规范化、去重、排序的包含后缀；空列表表示未指定，单个 . 表示无后缀。 |
| `exclude_ext` | array of string | 规范化、去重、排序的排除后缀，与 include_ext 互斥；空列表表示未指定。 |
| `extension_filtered_files` | integer | 已观测、硬链接去重后因扩展名过滤而未计入的普通文件数。 |
| `extension_filtered_bytes` | integer | 上述过滤文件的逻辑字节数；与 size_filtered_bytes 分类不重复，不是可清理容量。 |
| `largest_files` | array of object | 开启 `--top-files` 时的前 N 个已计入文件，结构见“大文件条目”。 |
| `excluded_directories` | integer | 实际遇到并按目录名排除的普通目录数，不包含未访问后代。 |
| `exclude_dirs` | array of string | 规范化、去重、排序后的目录排除名称；可以有规则但没有命中。 |
| `exclude_patterns` | array of string | 以 `/` 分段、大小写折叠、去重排序的根相对路径模式；可以有规则但没有命中。 |
| `pattern_excluded_directories` | integer | 实际遇到且因通配符而未展开的普通子目录数，不含已按 exclude_dirs 排除项或未知后代。 |
| `pattern_excluded_files` | integer | 实际遇到且因通配符而未计入的普通文件路径数，先于硬链接去重、扩展名及大小筛选。 |
| `extension_summary` | array of object | 开启 `--by-extension` 后的已计入文件分组，结构见“扩展名分组”。 |
| `directory_summary` | array of object | 开启 `--by-directory` 后的一级目录分组，结构见“目录分组”。 |
| `location_summary` | array of object | 开启 `--by-location` 后按系统位置分类已计入文件；未启用或无计入文件时为空数组。见“位置分类”。 |
| `type_summary` | array of object | 开启 `--by-type` 后按最后后缀推断的文件类型分组，结构见“文件类型分组”。未启用或无计入文件时为空数组。 |
| `ranking` | object 或 null | 指定 `--sort` 或 `--limit` 时的排序与条数限制结果，见“排序结果”。未指定时为 `null`。 |
| `tree_depth` | integer 或 null | 目录树展示深度，0 至 64，未启用时为 `null`。 |
| `directory_tree` | object 或 null | 树形统计根节点，结构见“目录树形占比”。未启用或无计入文件时为 `null`。 |
| `mtime_reference_utc` | string 或 null | 开启 `--by-mtime` 时使用的扫描起始 UTC 时刻，ISO 8601，固定九位小数和 `Z` 后缀。未开启时为 `null`。 |
| `mtime_buckets` | object | 开启 `--by-mtime` 后的文件修改时间分桶，结构见“修改时间分桶”。未开启时为 `{}`。 |
| `skip_reason_counts` | object | 原因字符串到计数的映射；键对应“跳过明细”的 reason，未发生的原因不输出。 |
| `skip_details` | array of object | 按遇到顺序保留前 100 个跳过项，结构见“跳过明细”。 |
| `skip_details_omitted` | integer | 超过明细上限而省略的跳过项数量。 |
| `partial` | boolean | 有读取错误、跳过项、实际目录/路径排除、大小/扩展名过滤文件、深度截断目录、提前停止，或开启修改时间分桶且 `unknown` 有计入文件时为真。硬链接正常去重不会单独使它为真。 |

`skipped = sum(skip_reason_counts.values()) = len(skip_details) + skip_details_omitted`。启用平面分组时，各组 `logical_bytes` / `file_count` 之和等于扫描对象中的总值。目录树按各层父子关系核对，详见“目录树形占比”。统计只代表已观测范围。`partial: false` 也不意味着扫描是原子快照。

深度是相对显式根目标的路径层级，根为 0、直属条目为 1。深度 N 的普通文件可计入，深度 N 的普通目录不调用 scandir、不访问其后代元数据；即使事实上为空也保守计一次 depth_limited_directories，因为未打开无法确认。单文件根在 N=0 仍可统计。达到目录深度边界不会停止其他分支，因此不占用 stop_reason；其非零计数独立使 partial=true、正常结束退出 2。全局数量/时长上限或中断仍保留原 stop_reason。链接/离线跳过及目录排除先于深度截断分类，不重复计数；目录分组仅包含实际计入的文件，不扩大深度边界。CSV 状态及 NDJSON summary 同样带这两个字段，文件明细不变；schema_version 仍为 1。

## 单位与统计口径

路径通配符在安全跳过之后匹配。子目录先按目录名排除，再按模式排除，最后判断深度截断；只记首个原因，不访问被排除目录的后代。显式根目录自身不匹配，单文件根按名称匹配。被排除文件路径不进入硬链接身份表，未排除别名仍可被计入。两个通配符排除计数只统计实际遇到的路径，不估算字节或遗漏后代数量。新增字段覆盖 JSON 扫描对象、CSV 状态和 NDJSON summary，文件列/事件不变，schema_version 保持 1。

扩展名过滤支持单个最后后缀（如 .TXT/txt 统一为 .txt），单个 . 表示无后缀；README、.env 没有后缀，archive.tar.gz 归 .gz。按大小写折叠后的文件名最后后缀分类，不检查内容。安全跳过和目录边界先执行；普通文件先按身份去重，再扩展名过滤，最后 min-size，只有全部通过才计入总量/排行/分组/文件事件。同一身份首次观测的路径决定分类，后续仅计 duplicates；不同后缀的硬链接别名可能受遍历顺序影响，与已有首路径归属口径一致。实际过滤至少一项（包括零字节项）即 partial=true，正常退出 2；无实际过滤则可完整退出 0。新增四字段覆盖 JSON 扫描对象、CSV 状态、NDJSON summary，文件列/事件不变，schema_version 保持 1。

最小文件阈值先于计入总量、排行、分组和文件事件，后于安全跳过与硬链接身份去重；同一身份首次观测决定计入或过滤，之后仅计 duplicates。实际过滤即 partial=true，正常结束退出 2；没有命中过滤时不会仅因配置阈值而标 partial。全被过滤不等于目标为空，即使仅过滤零字节文件也为 partial。阈值不限制目录枚举，也不触碰未知后代；max_files 仍只限制计入数，不限制过滤数或访问条目，max_seconds 仍为全局软限制。新增字段在 JSON 扫描对象、CSV 状态及 NDJSON summary 中保持一致，文件列/事件不变，schema_version 保持 1。

`1 MiB = 1048576` 字节，不是十进制 MB。`logical_mib` 是不带单位后缀的十进制字符串，固定三位小数、使用 `.`，恰好半值向上舍入。例如 0 字节为 `"0.000"`、65536 字节为 `"0.063"`、1048576 字节为 `"1.000"`。实现只做整数运算，不先转浮点数；大整数的原始字节数不损失精度。小于 0.0005 MiB 的非零占用也可能显示 `"0.000"`，不能据此判断为空。

字段只添加到路径扫描顶层或应用报告的非 null `scan`，覆盖 JSON、CSV stderr 状态和 NDJSON summary.report；应用清单、被拒绝应用的 null scan 不伪造大小。排行/分组继续保留原始字节字段，CSV 文件列和 NDJSON file 事件不增加 MiB。保存报告与 stdout 使用同一契约，schema_version 保持 1（兼容性增补）。

精确计算、比较及求和使用 `logical_bytes`，不要累加四舍五入后的展示值。逻辑长度不等于磁盘分配量：压缩、稀疏文件和分配单元可能使两者不同；本工具不测量实际分配量，也不推断可删除或可回收容量。部分扫描的两个字段都只表示已计入范围，不估算遗漏；是否完整仍看 partial、停止原因和退出码，完整扫描也不是原子快照。

## 扫描错误

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `path` | string | 读取失败的文件或目录路径。 |
| `message` | string | 系统错误说明，可能随平台和语言变化。 |

## 大文件条目

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `path` | string | 首次计入的文件绝对路径。 |
| `logical_bytes` | integer | 文件逻辑字节数。 |

按字节数降序，同大小按路径字符串降序。部分扫描的排行仅覆盖已计入文件。

## 扩展名分组

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `extension` | string | 文件名最后一个后缀，经 casefold；无后缀为 `""`。 |
| `logical_bytes` | integer | 本组已计入逻辑字节数。 |
| `file_count` | integer | 本组已计入普通文件数。 |

按字节数降序，同大小按扩展名字符串升序。文件名后缀不验证真实内容类型。

## 目录分组

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `path` | string | 组对应的绝对路径。 |
| `kind` | string | `directory`：一级子目录及后代；`direct_files`：根目录直属文件；`file`：显式目标是单文件。 |
| `logical_bytes` | integer | 本组已计入逻辑字节数。 |
| `file_count` | integer | 本组已计入普通文件数。 |

按字节数降序，同大小按路径字符串升序。只列出至少计入一个文件的组。跨目录硬链接仅归于首次计入路径所在组；缺席的组不能当作零占用。

## 文件类型分组

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `category` | string | `image`、`video`、`audio`、`document`、`code`、`archive` 或 `other`。 |
| `logical_bytes` | integer | 该类别已计入的逻辑字节数。 |
| `file_count` | integer | 该类别已计入且去重的文件数。 |

按字节降序，同大小按 category 升序。各类别的字节数和文件数合计等于扫描总量。命名推断本身不使扫描变为 partial。映射文件固定为项目自带的 file_types.json，七个类别必须齐全，other 的列表为空。后缀以点开头，仅允许小写 ASCII 字母或数字，后缀不能重复出现。启用时遇到无效映射会报错。schema_version 仍为 1。

## 排序结果

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `source` | string | `files`、`directory_summary`、`extension_summary` 或 `type_summary`。 |
| `sort` | string | `size` 按字节降序、`count` 按组内文件数降序、`name` 按名称升序。文件不接受 `count`。 |
| `limit` | integer 或 null | 最大展示条目数。文件排行默认 10，分组默认 `null` 表示展示全部。 |
| `entries` | array of object | 文件含 path、logical_bytes、file_count（固定 1）；分组条目结构与 source 对应的原分组相同。 |
| `omitted_count` | integer | 已计入范围内未展示的文件或分组条目数。 |
| `omitted_file_count` | integer | 未展示条目覆盖的已计入文件数。 |
| `omitted_logical_bytes` | integer | 未展示条目覆盖的已计入逻辑字节。 |

名称排序使用完整 path、extension 或 category 字符串，按 Unicode 码点升序。分组的 size/count 并列时按名称升序。文件 size 并列时按完整 path 降序，沿用旧 `--top-files`。文件排行只保留至多 limit 个候选，沿用同次扫描的计入顺序、过滤及硬链接去重。

原完整分组仍遵循其既有排序，排序及截取结果放入 ranking.entries。entries 中的文件数、字节数与各自 omitted 字段相加等于扫描总量。省略展示本身不改变 partial，其他扫描诊断继续反映观测缺口。新字段属于版本 1 的兼容增补。

## 目录树形占比

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `name` | string | 目录、显式单文件的名称，或分组标签「直属文件」「其他」。 |
| `kind` | string | `directory` 为可见目录，`file` 为显式扫描的单文件，`direct_files` 为所在目录的直属文件，`other` 为更深层文件。用此字段区分与分组标签同名的真实目录。 |
| `logical_bytes` | integer | 该项覆盖的已计入逻辑字节数。 |
| `file_count` | integer | 该项覆盖的已计入且去重的文件数。对 `other` 是合并的文件条目数。 |
| `share_percent` | string | 占整个扫描已计入逻辑字节的百分比，固定两位小数，四舍五入。总字节为零时各项为 `"0.00"`。 |
| `children` | array of object | 目录节点的子项依次为直属文件、子目录、其他，缺少计入文件的分组省略。叶节点数组为空。 |

根节点的文件数与字节数等于扫描对象的总量，每个目录节点的子项合计等于该目录节点。百分比按各项独立舍入。子目录按逻辑字节降序，再按大小写折叠名称及原名升序。硬链接分配至首次计入的路径。单文件根本身是叶节点。

展示折叠仅汇总已计入的后代，单独使用不会使报告标为 `partial`。`--max-depth` 仍是原遍历硬边界。CSV 文件列及 NDJSON 文件事件沿用原结构，树在结束汇总中。

## 修改时间分桶

开启 `--by-mtime` 时，以下键均存在，每桶包含两个非负整数 `file_count` 和 `logical_bytes`。各桶总和分别等于扫描对象的同名字段。时间差等于参考时刻减去修改时间，每天按 24 小时计。

| 键 | 时间差 |
| --- | --- |
| `lt_30d` | 0 天至不足 30 天 |
| `30_to_lt_180d` | 30 天至不足 180 天 |
| `180_to_365d` | 180 天至 365 天，含两端 |
| `gt_365d` | 超过 365 天 |
| `future` | 小于 0 天 |
| `unknown` | 已计入文件的修改时间无法获取或表示，包括超出 UTC 年份 0001 至 9999 的值 |

时间比较优先使用纳秒级文件元数据，实际精度取决于文件系统。元数据整体读取失败的文件只出现在扫描错误计数及明细中。存在未来时间本身不会使扫描标为 `partial`。

## 跳过明细

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `path` | string | 遇到的跳过项绝对路径。 |
| `reason` | string | 一个主要原因：`symbolic_link`、`reparse_point`、`offline`、`recall_on_open`、`recall_on_data_access`、`special_file`。 |

同一项只选择一个主要原因，优先级和处理边界见 [使用说明](storage-inspector.md#跳过原因与路径明细)。原因不是完整文件属性，也不能据此判断实际本地落盘量。

## 应用清单字段

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `applications` | array of object | 已读取的应用条目，结构见“应用条目”。 |
| `error_count` | integer | 注册表读取错误总数。 |
| `errors` | array of object | 前 100 条注册表错误，结构见“注册表错误”。 |
| `missing_locations` | array of string | 不存在的卸载根键位置；缺失本身不记读取错误。 |
| `source` | string | 当前为 `Windows uninstall registry`。 |

清单 `partial` 为 `error_count > 0`。无读取错误不代表枚举了所有安装方式；空清单遇到错误时不能当作未安装软件。按名称 casefold、版本、规范化安装路径、app_id 排序。

## 应用条目

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `app_id` | string | 当前清单身份 ID；版本/安装路径变化可能改变 ID，不是跨升级的稳定追踪键。 |
| `name` | string | 注册表显示名称。 |
| `publisher` | string | 发行商，缺失时为空字符串。 |
| `version` | string | 应用版本，缺失时为空字符串。 |
| `install_location` | string | 声明的安装位置，缺失时为空字符串，不代表应用全部数据位置。 |
| `uninstall_command` | string | 注册表中读取的卸载命令文本；仅作为数据输出，从不执行。 |
| `source` | string | 当前为 `注册表`。 |

## 注册表错误

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `location` | string | 注册表位置或枚举索引位置。 |
| `operation` | string | 失败阶段：当前为 `open_root`、`query_root`、`read_entry` 或 `read_value[N]`。 |
| `message` | string | 系统错误说明。 |
| `winerror` | integer or null | 系统提供的 Windows 错误编号；未提供时为 `null`。 |

## 单应用字段

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `requested_app_id` | string | 用户传入的应用 ID，包含未找到的 ID。 |
| `scope` | string | 当前为 `install_location_only`，只统计声明安装目录。 |
| `application` | object or null | 唯一选中的“应用条目”；没有唯一匹配则为 `null`。 |
| `scan` | object or null | “扫描对象”；扫描前拒绝目标或无法读取根目录时为 `null`，不生成零占用假报告。 |
| `inventory` | object | 选取应用时的清单诊断，结构见“内层清单诊断”。 |
| `error` | string | 可选；仅在无法开始安装目录扫描时出现。 |

顶层 `partial` 在清单有读取错误、扫描有缺口或无法开始扫描时为真。即使 `scan.partial` 为假，清单错误仍可使顶层为真；调用者应检查顶层。扫描中的访问失败放在 `scan.errors`，不添加顶层 `error`。

## 内层清单诊断

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `partial` | boolean | 应用清单是否存在读取错误。 |
| `error_count` | integer | 注册表错误总数。 |
| `errors` | array of object | 前 100 条“注册表错误”。 |
| `missing_locations` | array of string | 未找到的卸载根键。 |

## CSV 模式的状态报告

`--format csv` 的 stdout 不是 JSON；列契约为 `path,size,modified`，依次表示绝对路径、逻辑字节数和 UTC ISO 8601 修改时间（六位小数、`Z` 后缀；未知为空）。列值保留原路径，不进行公式转义。详见 [CSV 使用说明](storage-inspector.md#csv-文件明细)。

stderr 在结束时输出一行 JSON，沿用本文的版本和路径/单应用字段，并额外包含 `csv` 对象：`rows_written` 为成功写入的记录数，`missing_modified` 为无法表示修改时间的文件数，均为非负整数。后者非零使顶层 `partial` 为真，应用内层扫描状态不受该导出字段影响。默认 JSON 不添加此对象。

CSV 完整退出 0，部分结果或参数错误退出 2，中断退出 130，输出失败退出 1。参数错误、扫描前中断或输出失败可能没有 JSON 状态；输出过程中中断也不保证最后一条 CSV 或状态完整。不能仅凭表头或已有行判断完整性。

## NDJSON 文件事件

`--format ndjson` 是与默认 JSON 文档不同的流式容器，遵循同一 `schema_version: 1` 字段约定。用于 `--path` / `--app`，不用于 `--list-apps`。每个计入的去重普通文件输出一行，按遍历顺序，不保证排序；硬链接仅输出首次计入的路径。每行独立 JSON，不包含表头或空行。

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `schema_version` | integer | 当前为 `1`；约束此事件及结束报告的兼容语义。 |
| `event` | string | 固定为 `file`。 |
| `path` | string | 计入文件的绝对路径；Unicode、引号及换行通过 JSON 转义保留。 |
| `size` | integer | 非负逻辑字节数，不代表实际分配量或可清理容量。 |
| `modified` | string or null | UTC ISO 8601，六位小数、Z 后缀；不可表示或缺失为 null。 |

## NDJSON 结束事件

正常结束或可报告的部分扫描仅输出一个结束事件，位于所有文件事件之后；空目录仅有此行。新可选字段可增补；解析器应忽略未知字段。新增事件类型时解析器不得把未知事件当作 file 或结束信号；改变既有字段含义/类型须按版本兼容约定处理。

| 字段 | JSON 类型 | 含义 |
| --- | --- | --- |
| `schema_version` | integer | 当前为 `1`，与 report.schema_version 一致。 |
| `event` | string | 固定为 `summary`。 |
| `exit_code` | integer | 输出此事件时预计退出码：0 完整、2 部分、130 扫描中断；最终进程退出状态仍须检查。 |
| `report` | object | 与对应路径/应用 JSON 报告相同的字段，额外包含 ndjson 诊断对象。 |

`report.ndjson` 包含非负整数 `files_written`（成功写入并刷新到输出流的文件事件数）与 `missing_modified`（修改时间不可表示的计数）。后者非零使 report.partial 为真，完整扫描退出码由 0 变为 2；应用内层 scan.partial 仍只反映扫描缺口。正常情况下 files_written 等于路径报告 file_count 或应用报告 scan.file_count；中断发生在记录形成与写出之间时可能更少，仍明确标记部分结果。

`report` 保留跳过/错误/排除及停止原因；启用可选排行/分组时也保留相应字段。被拒绝的应用目标输出 summary（report.scan 为 null、partial 为真），不伪造空扫描。默认 JSON 与 CSV 不新增 ndjson 字段。

扫描期间 Ctrl+C：在可以安全形成报告时输出 partial=true、exit_code=130 的结束事件。初始化/注册表读取阶段中断没有结束事件；记录写入或刷新时中断退出 130，不追加 summary，因为尾行可能已损坏。写入/刷新失败退出 1，不重试或继续扫描。若 summary 已写入但最终刷新失败，行内 exit_code 可能仍为 0，进程却非零，不能仅凭结束行认定成功。强制终止也可能留下无结束事件或不完整行。

完整流必须满足：每行可解析、最后一个事件为 summary、report.partial=false、结束事件 exit_code=0 且进程退出码为 0。即便已有每行均合法，缺 summary 也不完整。输出采用 ASCII JSON 转义（同时兼容 UTF-8），每条事件换行并立即刷新；底层 Windows 文本流可能使用 CRLF。刷新不是磁盘持久化保证。

## 退出码与无报告情形

下表为默认 JSON 模式；CSV 模式见上节。

| 退出码 | 输出 |
| --- | --- |
| `0` | JSON 报告完整（范围仍受上述限制）；`--help` 则输出用法文本。 |
| `2` | 扫描/清单部分结果输出带版本的 JSON；参数无效或平台不支持时仅 stderr 错误，不输出 JSON。 |
| `130` | 遍历中断时输出带版本的部分报告；报告尚未形成时中断则仅 stderr 提示。 |

不要只凭退出码 2 断定存在 JSON，需检查 stdout。强制终止或输出过程再次中断不保证完整 JSON。报告包含本机路径、应用信息和卸载命令，分享前应脱敏。

## 位置分类

`--by-location` 仅分类显式扫描范围内已经计入、过滤并硬链接去重后的普通文件，不扫描分类根目录，不读正文，也不推断应用归属或可删除容量。每个非空分组包含 `category`（string）、`logical_bytes`（integer）、`file_count`（integer），按 category 升序。分组字节数/文件数之和分别等于本次扫描 logical_bytes/file_count，包括提前停止的部分结果。

类别为 `program_files`、`program_data`、`app_data`、`other`、`unknown`。Windows 从当前进程的 ProgramFiles、ProgramFiles(x86)、ProgramW6432、ProgramData、APPDATA、LOCALAPPDATA 环境变量读取可用绝对本地路径；不硬编码用户名，也不枚举其他用户配置。采用不解析链接的大小写无关路径段匹配，嵌套根选择最具体的根，同等具体但类别冲突时归 unknown。环境值是当前进程的分类依据，并非系统目录真实性认证。

未匹配路径只有在三类根均至少已知一处时归 other；根不完整、路径无法识别或非 Windows 平台归 unknown。不存在的分类目录不会被访问或推测大小。unknown 不表示扫描失败，不单独改变 partial。跨位置硬链接按扫描中首个被计入的路径归类，只计一次；扫描顺序可能影响分组归属，合计不变。`--app` 仍仅扫描安装目录，不为本功能追加用户数据目录。JSON 扫描对象、CSV 的 stderr 状态、NDJSON summary.report 共用该字段契约。

## 扫描错误明细上限

`--max-error-details N` 只控制 --path 或 --app 扫描对象中的错误明细，不改变错误总数、扫描范围、是否继续遍历、partial、原有退出码或跳过记录。默认 100 保持既有行为；0 不保留扫描错误路径/消息，但仍计数并返回部分结果。该选项不能用于 --list-apps，也不改变 --app 的 inventory.errors：注册表错误仍采用原固定 100 条上限。扫描无法开始时 scan 仍为 null，已有顶层错误说明也不由此参数隐藏。

error_count 是实际捕获的读取错误事件数，不估算未打开目录的后代条目；同一路径不同事件可能分别计数。新增 error_details_omitted 是明细条数差，不是遗漏文件数。新增字段属于 schema_version 1 的兼容增补。JSON、CSV stderr 状态、NDJSON summary.report 均使用同一扫描对象契约。

## 可选进度诊断与报告的分离

`--progress` 是 stderr 上的独立诊断流，不改变 schema_version 1 的报告字段，不写入 --output。其行格式为 `progress {JSON}`，JSON 含 state、file_count、logical_bytes、error_count、skipped、duplicates、partial、stop_reason。计数和字节数来自当前扫描状态；state 为 scanning 或 finished，finished 不代表报告输出成功或扫描完整。报告、NDJSON summary 和退出码仍为最终结果依据。

普通更新至多每秒一次，最终更新无条件发送；仅在扫描循环推进时触发，不预扫总量、不承诺阻塞期间更新。CSV stderr 的无前缀最终 JSON 状态在进度行之后输出。默认关闭时不增加任何进度行；使用方式与失败边界见 storage-inspector.md。


## 二次计数核验

`--verify` 只在显式 --path 或 --app 范围再计数一次普通文件，继承目录名/路径/扩展名/最小大小过滤、硬链接去重和深度边界，不读取文件正文。两遍合计最多访问 min(--max-entries, 10000) 个条目，共用 min(--max-seconds, 10) 秒软时限；未指定时分别为 10000 与 10。第一遍的 entries_visited 与第二遍的 second_entries_visited 分开报告，二者之和不超过 entry_limit。达到边界时保守视为未完整核验。

verification 默认 null；启用后为对象，包含 status、reason、first_count、second_count、difference、second_entries_visited、second_error_count、second_skipped、second_stop_reason、entry_limit、time_limit_seconds。status 为 counts_match、count_mismatch 或 incomplete。只有两遍均完整遍历所选范围才给 difference，值为 second_count 减 first_count；没有执行第二遍时 second_count 为 null，任何未完整核验的 difference 为 null。数量不一致或未完整核验使扫描 partial=true，正常退出 2；核验阶段中断为 130。第一遍的文件数、字节数、文件明细和分组保持原观察值，不用第二遍覆盖。

错误、链接/离线跳过、停止上限及未展开的深度目录均不得报告 counts_match。显式过滤可比较过滤后的文件数，但原 partial 标记保留；counts_match 不会把部分报告改为完整。两次计数相同仅说明数量相同，不证明文件名、身份、正文或大小一致，也不是原子快照。CSV 只在 stderr 状态附带该对象，NDJSON 只在 summary.report 附带；第二遍不重复输出文件行或事件。schema_version 仍为 1。
