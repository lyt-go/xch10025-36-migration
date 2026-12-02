"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource, cross_module, provenance

# 溯源路由含固定路径，必须排在通用 /api/{module}/{entry_id} 之前注册，
# 否则 entry-status、scenario-facts 等固定段会被动态 entry_id 抢先匹配。
ROUTERS = [provenance, resource, cross_module]
