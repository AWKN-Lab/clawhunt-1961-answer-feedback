# 验收证据（ClawHunt #1961，S3-KB-026，第二轮返工版 2026-11-28）

样品仓：https://github.com/AWKN-Lab/clawhunt-1961-answer-feedback

返工针对 GPT 终审 2026-11-28 的必改 M4–M7：鉴权身份不再信任
payload、cited_n 解析、错误返回真实 HTTP 状态码、重复纠错覆盖
不新增；第二轮返工针对第二轮终审必改 M11：X-Auth-User-Id 明确
定性为样品鉴权桩，正式实现由可信认证中间件注入身份。以下输出
均为第二轮返工后实测。

## 回归测试

命令：`python -m pytest -q tests/`

```text
37 passed, 1 warning in 1.39s
```

37 个测试：tests/test_feedback.py 25 个（含 M4 4 个、M5 6 个、
M7 3 个），tests/test_http_status.py 8 个（TestClient 实测 HTTP
状态码，含 M11 伪造头冒用），tests/test_auth_stub.py 4 个
（M11 桩边界：桩原样信任头、生产只认中间件、伪造头被忽略、
无中间件身份 401）。1 条 warning 是 Starlette 的 httpx 弃用提示，
不影响结果。

## 变异自证

命令：`python scripts/mutation_check.py <pytest 解释器>`

```text
A-phase: 37 passed, 1 warning in 1.30s
M1-upsert-append: returncode=1 restored_sha_ok=True
M2-correction-no-comment-check: returncode=1 restored_sha_ok=True
M3-gap-write-removed: returncode=1 restored_sha_ok=True
M4-impersonation-guard-removed: returncode=1 restored_sha_ok=True
M5-cited-mismatch-check-removed: returncode=1 restored_sha_ok=True
M6-http-error-dict: returncode=1 restored_sha_ok=True
M11-production-identity-from-header: returncode=1 restored_sha_ok=True
C-phase: 37 passed, 1 warning in 0.83s
MUTATION CHECK: PASS (mutants caught 7/7)
```

## 有用率：两个场景，数据集不同，数值不矛盾

演示脚本：`python scripts/demo_evidence.py`

```text
scene A (acceptance demo): u1 ans-1 useful, u2 ans-1 useful, u3 ans-2 not_useful, u4 ans-2 not_useful
useful rate doc-a: {'useful': 2, 'total': 4, 'rate': 0.5}  (2/4 = 0.5)
scene B (unit-test scene): u1/u2/u3 ans-1 useful, u4 ans-2 not_useful
useful rate doc-a: {'useful': 3, 'total': 4, 'rate': 0.75}  (3/4 = 0.75)
```

- 场景 A（验收演示）：u1/u2 对 ans-1 提交 useful，u3/u4 对 ans-2
  提交 not_useful；两回答都属于 doc-a，有用 2、总数 4、比率 0.5。
- 场景 B（单元测试 test_useful_rate_by_doc）：u1/u2/u3 对 ans-1
  提交 useful，u4 对 ans-2 提交 not_useful；doc-a 有用 3、总数 4、
  比率 0.75。两个场景数据集不同，0.5 与 0.75 各自成立。

## 反馈接口实际输出（TestClient 实测 HTTP 状态码）

演示脚本：`python scripts/demo_evidence.py`（后半段）

```text
repeat correction, records: 1 latest content: 'second version'
HTTP correction without comment -> 422 (detail: correction requires comment)
HTTP payload user_id u2 with auth u1 -> 403
HTTP arbitrary cited_chunk_id -> 422
HTTP no auth header -> 401
HTTP valid correction -> 200 assignee: chunk-a1 -> owner-alice
```

- M4：无 X-Auth-User-Id 头返回 401；头是 u1、payload 里 user_id
  是 u2 返回 403；payload user_id 与头一致时正常通过。
- M5：cited_n=1 在 ans-1 上解析为 chunk-a1；同时传
  cited_chunk_id chunk-b1 返回 422；cited_n 缺失、越界（0 或 2）
  或非整数同样返回 422。
- M6：correction 未填 comment 实际 HTTP 状态码就是 422，不是
  返回错误字典配 200。
- M7：同一用户对 ans-3 两次提交纠错，corrections 记录只剩 1 条，
  内容为最新一次的 second version。

## M11 鉴权桩边界（第二轮返工）

演示脚本：`python scripts/demo_evidence.py`（末段）

```text
sample stub, header u2 -> 'u2' (forgeable, test-only)
production, middleware u1 + forged header u2 -> 'u1' (header ignored)
production, no middleware identity -> 401
```

- 样品桩 `extract_sample_auth_user_id` 原样返回头值，不做任何
  校验：伪造 X-Auth-User-Id: u2 的调用在样品里会被记为 u2
  （HTTP 测试 test_http_forged_header_impersonates_in_sample 实测
  200，记录 user_id 为 u2）。桩不声称防伪造，这正是它只能留在
  样品测试环境的原因。
- 正式实现接入点 `production_identity_from_middleware` 只读中间件
  注入的 `request.state.authenticated_user_id`：中间件身份 u1、
  伪造头 u2 时返回 u1，头被彻底忽略；无中间件身份时返回 401，
  即使头里带了身份。变异 M11（生产函数改读头）被
  test_production_identity_ignores_forged_header 抓住。

逐条对照验收标准：

- AC1 同一用户对同一回答重复提交只保留最新一条：u1 对 ans-1 先 useful 后
  not_useful，feedback 表只剩 1 行，最新类型为 not_useful。
- AC2 correction 未填 comment 返回 422：无 comment 提交 correction，
  TestClient 实测 HTTP 状态码 422；有 comment 且 cited_n=1 的
  correction 生成 kb_correction 记录，answer_id ans-3、
  cited_chunk_id chunk-b1、content "wrong figure"、status open、
  指派给被引文档负责人 owner-bob。
- AC3 not_useful 反馈能在知识缺口列表中查到：not_useful 提交后
  list_gaps 返回 1 条，answer_id ans-1、source feedback；覆盖为 useful
  后缺口消失（测试 test_not_useful_overwritten_removes_gap）。

## 一键自测

命令：`bash setup.sh`

```text
== 1/3 pytest ==
37 passed
== 2/3 mutation check ==
MUTATION CHECK: PASS (mutants caught 7/7)
== 3/3 MANIFEST check ==
SELFTEST: PASS
```
