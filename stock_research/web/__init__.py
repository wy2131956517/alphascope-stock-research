"""前端数据契约导出层（Nuxt 页面消费的 JSON）。

每个页面的 Python 生成器原本把数据直接拼进 HTML；迁移到 Nuxt 后，改为在这里
把同一份数据输出为 docs/data/<page>.json。M0 先落地「三视角」样板页。
"""