# API

POST /api/analyze — JSON `{"text":"..."}`, ответ 201: analysis_id, characters (canonical_name, mentions с text/start/end, count), graph (nodes с id/count, edges с source/target/weight), warnings.

GET /api/health — статус процесса (не проверяет загрузку модели).
GET /api/analyses/{id} — полный JSON.
GET /api/analyses/{id}/characters?min_count=2&sort=count — фильтр и сортировка (count или name).
GET /api/analyses/{id}/graph — граф.
GET /api/analyses/{id}/top?limit=5 — самые частотные персонажи.

422 — некорректный ввод; 404 — неизвестный или удалённый из памяти анализ. Вес ребра — число предложений с обоими персонажами, повторения внутри предложения не увеличивают вес.

`warnings` может содержать предупреждение о дополнительных упоминаниях, восстановленных по известным именам; такие случаи рекомендуется проверять в исходном контексте. Формат ответа не изменён.
