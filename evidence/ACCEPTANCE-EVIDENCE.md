# 验收证据（ClawHunt #1961，S3-KB-026）

样品仓：https://github.com/AWKN-Lab/clawhunt-1961-answer-feedback

## 回归测试

命令：`python -m pytest -q tests/`

```text
............                                                             [100%]
12 passed in 0.10s
```

## 变异自证

命令：`python scripts/mutation_check.py <pytest 解释器>`

```text
A-phase: 12 passed in 0.02s
M1-upsert-append: returncode=1 restored_sha_ok=True
M2-correction-no-comment-check: returncode=1 restored_sha_ok=True
M3-gap-write-removed: returncode=1 restored_sha_ok=True
C-phase: 12 passed in 0.03s
MUTATION CHECK: PASS (mutants caught 3/3)
```

## 反馈接口实际输出

演示脚本：对虚构数据依次提交 useful、not_useful、correction
（`submit_feedback` 直接调用，与路由返回同一信封）。

```text
repeat submit, rows: 1 latest type: not_useful
gaps after not_useful: [('ans-1', 'feedback')]
useful rate doc-a: {'useful': 2, 'total': 4, 'rate': 0.5}
correction: {'answer_id': 'ans-3', 'cited_chunk_id': 'chunk-b1', 'content': 'wrong figure', 'status': 'open', 'assignee': 'owner-bob'}
correction without comment -> 422 correction requires comment
```

逐条对照验收标准：

- AC1 同一用户对同一回答重复提交只保留最新一条：u1 对 ans-1 先 useful 后
  not_useful，feedback 表只剩 1 行，最新类型为 not_useful。
- AC2 correction 未填 comment 返回 422：无 comment 提交 correction 抛
  FeedbackError，status 422；有 comment 的 correction 生成 kb_correction
  记录，answer_id ans-3、cited_chunk_id chunk-b1、content "wrong figure"、
  status open、指派给被引文档负责人 owner-bob。
- AC3 not_useful 反馈能在知识缺口列表中查到：not_useful 提交后
  list_gaps 返回 1 条，answer_id ans-1、source feedback；覆盖为 useful
  后缺口消失（测试 test_not_useful_overwritten_removes_gap）。

## 一键自测

命令：`bash setup.sh`

```text
== 1/3 pytest ==
12 passed in 0.10s
== 2/3 mutation check ==
MUTATION CHECK: PASS (mutants caught 3/3)
== 3/3 MANIFEST check ==
SELFTEST: PASS
```
