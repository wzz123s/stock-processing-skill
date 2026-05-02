# Stock Processing Workflow Skill

专业的股票数据处理工作流skill，实现完整趋势阶段分析和关键技术指标计算。

## 功能特性

- ✅ 前复权价格计算
- ✅ SMA均线分析（SMA5、SMA13、SMA55）
- ✅ 趋势信号识别（good/bad信号）
- ✅ 完整趋势阶段分析
- ✅ way/way_s/vol_way指标计算
- ✅ 趋势持续时间和波动幅度计算

## 核心概念

### 趋势信号定义
- **good信号**：下跌阶段结束的信号点（回调低点）
- **bad信号**：上涨阶段结束的信号点（反弹高点）

### 完整趋势阶段

**完整下跌阶段** = good1→bad1最高值 + bad1→good2最低值（在good2点记录）

**完整上涨阶段** = bad1→good2最低值 + good2→bad2最高值（在bad2点记录）

## 文件结构

```
stock-processing-skill/
├── README.md
├── SKILL.md
├── scripts/
│   ├── simple_process.py      # 单只股票处理
│   ├── test_5_stocks.py      # 5只股票测试
│   └── stock_test_50.py       # 50只股票主脚本
└── references/
    └── TREND_ANALYSIS.md     # 趋势分析详细文档
```

## 安装使用

### 方法1：通过skills.sh安装
```bash
npx skills add https://github.com/your-username/stock-processing-skill
```

### 方法2：直接下载
下载后放入项目的`.trae/skills/`目录

## 数据路径

- 输入：`F:\stock\stock_everyday\{code}.csv`
- 输出：`F:\stock_output\{code}.csv`

## 验证案例

以000001.SZ为例：
- 完整下跌阶段：最高1.899，最低0.351，持续70天，幅度-82%
- 完整上涨阶段：最低0.351，最高2.422，持续46天，幅度589%

## 适用场景

- 股票数据处理和分析
- 趋势跟踪和阶段划分
- 技术指标计算
- 量化交易策略研究

## License

MIT
