# Naiyue Test Agent 真实变更题集

这一组以主测试 Agent 为待测产品。每个需求家族从 Git 历史取一项可验证的变更，给出两道面向测试设计的自然语言委托。题目是根据已提交材料拟写的，并非线上用户原话。规则和测试有逐行出处，业务答案目前是制题者复核的初稿。应用部署、真实模型成绩及正式审核分开登记。

## 如何使用

| 文件或目录 | 给谁用 |
|---|---|
| [tasks.jsonl](tasks.jsonl) | 主 Agent 的委托。按题目所属家族，在对应历史库运行，将附件单独传入。 |
| [questions](questions) | 同版语料下给检索底座的固定问题。每个文件只对应一个历史快照，文件名等于任务卡的 corpus_ref。 |
| [sources.json](sources.json) | 按完整 Git 提交、原文件路径、字节 SHA-256 和行号复现资料。模型只能看到下面导出的 knowledge 和调用方附件。 |
| [review.md](review.md) | 仅供评审。列出必要事实、误判、历史来源、变更后交叉核对的测试，以及固定子题的父任务。 |

历史库收录选定的**完整旧文档与测试文件**，另加入同一提交下的其他候选文档。Markdown 按原路径保存，测试源码作为普通文本保存为追加 `.md` 后缀的文件，因此行号与原文件一致。对应需求的附件只截取变更版中指定的连续原文。即使两版文件同名，也分别按自己的提交读取。这是小范围业务检索基准，Agent 项目文档保留其原有结构，模块名称按历史资料判断。后续若测整库长尾或严格的 L0/L1/L2 导航，需要另设语料范围。

## 按冻结的 Git 版本生成可用资料

在 RAG 仓库根目录执行下面的命令。第二个路径选一个尚不存在的本地目录。只读取 Agent 仓库的 Git 对象，不需要切换分支。输出每个家族的 `knowledge/` 和 `attachment.md`。可将整个生成目录复制到开发机。

```sh
python3 - /Users/zmw/naiyue-test-agent data/agent-project-v2 <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
import sys

repo, output = map(Path, sys.argv[1:])
manifest = Path('examples/knowledge-tasks/v2/agent-project/sources.json')
families = json.loads(manifest.read_text(encoding='utf-8'))['families']
files = {}
for family in families:
    destination = output / family['id']
    for item in family['corpus'] + [family['attachment']]:
        attachment = item is family['attachment']
        revision = family['change'] if attachment else family['base']
        raw = subprocess.check_output(['git', '-C', str(repo), 'show', revision + ':' + item['path']])
        if hashlib.sha256(raw).hexdigest() != item['sha256']:
            raise SystemExit('Source digest mismatch: ' + item['path'])
        if attachment:
            raw = b''.join(raw.splitlines(keepends=True)[item['start']-1:item['end']])
            if hashlib.sha256(raw).hexdigest() != item['excerpt_sha256']:
                raise SystemExit('Attachment digest mismatch: ' + item['path'])
            target = destination / 'attachment.md'
        else:
            target = destination / 'knowledge' / item['output']
        files[target] = raw

output.mkdir(parents=True, exist_ok=False)
for target, raw in files.items():
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
print(f'{len(families)} families, {len(files)} files -> {output}')
PY
```

本机已按清单导出 8 份附件与 52 份历史材料（按家族计），11 个子题均由现有读取器读入。用 1000 字符、重叠 300 字符通过正式 Markdown 加载和切分得到 780 个块，诊断包括 8 条原子块超长和 1 条文内表头行号过时。该检查覆盖材料解析，Embedding 审计、索引构建与模型质量需另行实跑。

一次只摄取目标家族的 `knowledge/`。对应的 `attachment.md` 只给 Agent，固定检索题只使用问句。评审卡、材料清单和变更后的测试均留在评审侧。验收时记录实际 revision 与语料指纹。生成材料可以用于检索和配对实验，正式 Recall、nDCG 及模型选型仍需冻结对应的题目标签和等价出处。
