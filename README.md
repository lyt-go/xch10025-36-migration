# 野生动物追踪与研究系统

生态学家、野外考察队员和数据分析师共同追踪野生动物活动轨迹，记录行为观测数据，分析种群迁徙规律后按研究周期汇总报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/provenance.py  观测引用溯源/订正审核/复算/回滚接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/provenance.py  溯源领域规则（订正、复算、入口回滚）
│   ├── app/provenance_seed.py   旧来源描述→观测引用的幂等迁移与场景事实
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          内存数据仓库与示例数据（含设置表与嵌套写事务）
│   └── tests/e2e_provenance.py  溯源端到端回放（32 项断言）
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 物种登记 | `species_register` | 物种档案 | 物种名称、保护等级、分布区域 |
| 追踪设备 | `tracking_device` | 设备档案 | 设备编号、设备类型、佩戴对象 |
| 位置记录 | `location_record` | 位置数据 | 设备编号、经纬度、海拔高度 |
| 行为观测 | `behavior_observe` | 观测记录 | 观测对象、行为类型、起止时间 |
| 栖息地调查 | `habitat_survey` | 调查数据 | 调查区域、植被类型、水源距离 |
| 种群普查 | `population_census` | 普查记录 | 普查区域、目标物种、调查方法 |
| 迁徙路线 | `migration_track` | 迁徙路径 | 追踪个体、起点区域、途经区域 |
| 救护记录 | `rescue_record` | 救护档案 | 救护对象、发现地点、伤病情況 |
| 遗传样本 | `genetic_sample` | 样本档案 | 样本编号、来源个体、样本类型 |
| 巡护记录 | `patrol_record` | 巡护日志 | 巡护路线、巡护人员、发现情况 |
| 影像档案 | `photo_archive` | 影像记录 | 拍摄对象、拍摄地点、影像类型 |
| 研究成果 | `research_output` | 研究产出 | 成果标题、研究主题、作者团队 |
| 威胁评估 | `threat_assessment` | 评估报告 | 评估对象、威胁类别、威胁程度 |
| 装备管理 | `equipment_mgmt` | 装备档案 | 装备名称、装备类型、购入日期 |
| 公众宣教 | `public_education` | 宣教资料 | 资料名称、宣教主题、目标受众 |
| 合作项目 | `cooperation_project` | 项目档案 | 项目名称、合作机构、项目周期 |
| 数据分析 | `data_analysis` | 分析记录 | 分析主题、数据来源、分析方法 |
| 年度总结 | `annual_summary` | 总结报告 | 报告年份、覆盖物种、主要发现 |

## 观测引用溯源（行为观测 → 数据分析 L6 链）

旧版数据分析的自由文本「数据来源」已迁移成可回查的观测引用，入口为侧边导航「观测引用溯源」
（路由 `#/provenance`，后端前缀 `/api/provenance`）。规则与实现：

- **只补缺不改写**：迁移只追加 `source_references`、`corrections`、`recalculations` 等独立字段，
  旧报告原结论与旧文本字段原样保留、锁定不可覆盖（`app/provenance_seed.py`，重复启动幂等）。
- **甲/乙两份旧报告**：甲（`data_analysis#7`）绑定可核原观察 `behavior_observe#8`（18 只）；
  乙（`data_analysis#8`）来源标记为不可回查，只能回看原材料与出处未明说明，
  后端拒绝乙绑定当前观测复算（不能用当前观测冒充历史输入）。
- **迟到订正（CR-xxxx）**：只能从行为观测原记录详情页发起，挂在该观测下而**不新增独立观测**；
  同字段待审订正不得重复登记。由另一位审核员独立审核（办理人 ≠ 请求人），审核页可对照原值/新值，
  审核成功产生可回查的订正确认号；待审核/已退回的确认号一律不能用于复算。
- **复算（RC-xxxx）**：必须绑定该次采用说明——原观测（原口径）或已获准订正确认号（更正口径），
  结果凭据明确写出实际采用的版本。同题数字事实：原口径 18 只较前夜已核 20 只**少 2**；
  迟到更正获准后 21 只较基线**多 1**，且原观测此后仍可按旧口径复算。
- **入口回滚**：可在新入口与旧入口（旧字段）间切换并留办理痕。回滚期间仅旧入口可登记复算确认
  （记录办理人、标记 `rolled_back`）；恢复新入口后，回滚期登记仍然有效，两次编辑各自事实可回查。

端到端复验（全新库）：删除 `backend/runtime/workbench.sqlite3` 后重启后端，执行
`python3 -I backend/tests/e2e_provenance.py`（32 项断言，仅用标准库）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
