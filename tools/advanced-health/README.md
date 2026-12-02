# Slurm 健康读取模板

Python 3.10+、OpenSSH、已有可用 SSH config host alias。目标节点须提供 Slurm `squeue` / `sacct`。使用已有密钥/agent；严格核验 known_hosts。

```sh
python slurm_health.py --host my-cluster --job 123 --output health.json --dry-run
python slurm_health.py --host my-cluster --job 123 --output health.json
python -m unittest discover -v
```

默认取当前用户队列，提供 `--job` 时加查指定作业退出状态。结果含开始时间、命令SHA、退出码及原始输出。此发行模板将原生产传输脚本改为标准 OpenSSH 配置；离线测试覆盖命令生成与job参数约束，远端按各站点配置后验证。

项目专用恢复脚本依赖原任务池、fenced token、科学输入SHA、checkpoint、唯一intent和站点资源策略。公共任务池提供可配置租约/worker基础组件；特定生产恢复批次不作为通用恢复命令发布。
