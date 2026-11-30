const main = document.querySelector("#main");
const filters = new URLSearchParams(location.search);
const path = location.pathname.split("/").filter(Boolean);
const api = (part, params = {}) => {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value != null && value !== ""));
  return "/api/" + part + (query.size ? "?" + query : "");
};
const enc = encodeURIComponent;
const LABELS = {
  success: "成功", rejected: "拒绝", timeout: "超时", failed: "失败", cancelled: "取消",
  unfinished: "未观测到结束", completed: "已完成", timed_out: "超时", interrupted: "中断", running: "进行中",
  complete: "完整", partial: "部分", recording: "写入中", pending: "待落盘",
  unavailable: "暂无可读归档", disabled: "已关闭", ok: "完成", empty: "无候选", skipped: "已跳过", unrecorded: "未记录",
  task_start: "原始委托", task_finish: "最终答复", snapshot: "知识库快照", model_request: "模型调用",
  model_response: "模型响应", tool_request: "工具调用", tool_result: "工具结果",
  search_start: "检索", retrieval_timing: "检索等待与执行", dense: "Dense", sparse: "Sparse", fusion: "融合", rerank_output: "重排", final: "最终证据",
  question: "问题", attachment: "附件", result: "最终答复与来源", chunk_body: "当时原文", passage: "证据段落",
  executing: "检索执行", queued: "检索排队", draining: "检索收尾", waiting_for_permit: "等待检索许可",
  agent_inflight: "在途委托", cpu_percent: "宿主 CPU", rss_bytes: "宿主 RSS"
};
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value != null) node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter(value => value != null));
  return node;
}
const label = (key) => LABELS[key] ?? key ?? "未记录";
const present = (value) => value == null ? "—" : String(value);
const formatTime = (value) => value == null ? "—" : new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false
}).format(new Date(value / 1000));
const duration = (value) => value == null ? "—" : (value / 1000).toFixed(2) + " s";
const link = (url, text) => el("a", {href: url}, text);
const empty = (text) => el("p", {class: "empty", role: "status"}, text);
const panel = (title, ...body) => el("section", {class: "panel"}, el("h2", {}, title), body);
const queryURL = (base, params) => api(base, params).slice(4);
const pill = (key) => el("span", {class: key === "failed" ? "bad" : key === "success" ? "ok" : ["timeout","rejected"].includes(key) ? "warn" : "muted"}, label(key));
const tables = (head, rows) => el("div", {class: "scroll", tabindex: "0", "aria-label": head.join("，")},
  el("table", {}, el("thead", {}, el("tr", {}, head.map(x => el("th", {scope: "col"}, x)))),
  el("tbody", {}, rows.map(row => el("tr", {}, row.map(x => el("td", {}, x)))))));
const metrics = (items) => el("section", {class: "metrics", "aria-label": "指标"},
  items.map(([name, value, note]) => el("div", {class: "metric"},
    el("small", {}, name), el("strong", {}, present(value)), note && el("small", {}, note))));
const options = (list, selected) => list.map(([value, text]) =>
  el("option", {value, selected: String(value) === String(selected) ? "" : null}, text));

async function read(url, signal) {
  const response = await fetch(url, {signal, cache: "no-store"});
  const body = await response.json();
  if (!response.ok) throw Error(body.code || "请求失败 · HTTP " + response.status);
  return body;
}

function errorMessage(error) {
  const text = {
    monitor_storage_unavailable: "暂时无法读取归档或运行库。",
    monitor_archive_invalid: "这份归档暂时无法回放。",
    trace_task_not_found: "没有这条可读归档，记录可能已过期。",
    trace_payload_not_found: "这份正文未留存或已过期。",
    monitor_attempt_not_found: "该请求记录不可读或已过期。"
  };
  return empty(text[error.message] ?? error.message);
}

function rows(items, archived = false) {
  return tables(["结束时间", "请求 ID", "结果", "耗时", "归档", "详情"], items.map(row => [
    formatTime(row.ended_us ?? row.finished_us),
    el("span", {class: "code"}, row.request_id ?? row.upstream_call_id ?? "未记录"),
    pill(row.status ?? row.run_status ?? "unfinished"),
    duration(row.elapsed_ms ?? (row.summary?.elapsed_seconds == null ? null : row.summary.elapsed_seconds * 1000)),
    pill(row.archive_status ?? "unavailable"),
    link(archived ? "/traces/" + enc(row.task_id) : "/requests/" + enc(row.attempt_id), "查看")
  ]));
}

async function overview() {
  const minutes = filters.get("minutes") || "60";
  const picker = el("select", {"aria-label": "时间范围"}, options([[15, "最近 15 分钟"], [60, "最近一小时"], [1440, "最近 24 小时"], [10080, "最近 7 天"]], minutes));
  picker.onchange = () => { location.search = new URLSearchParams({minutes: picker.value}); };
  const refresh = el("button", {type: "button"}, "刷新");
  const content = el("div", {"aria-live": "polite"});
  const message = el("p", {class: "meta", role: "status"});
  main.append(el("div", {class: "heading"}, el("h1", {}, "服务概览"),
    el("div", {class: "controls"}, picker, refresh)), message, content);
  let controller;
  async function load() {
    controller?.abort();
    controller = new AbortController();
    try {
      const data = await read(api("overview", {minutes}), controller.signal);
      const latest = data.latest;
      message.textContent = latest ? (latest.stale ? "采样已中断 · 最近采样 " : "最近采样 ") + formatTime(latest.sampled_us) +
        " · " + Intl.DateTimeFormat().resolvedOptions().timeZone : "暂无宿主采样";
      if (data.coverage === "partial") message.textContent += " · 其后的请求仅统计已记录数据";
      const window = {from_us: data.from_us, to_us: data.to_us};
      const stats = metrics([
        ["已结束请求", data.total || (data.coverage === "observed" ? 0 : null), data.coverage !== "observed" ? "仅已观测" : null],
        ...["p50", "p95", "p99"].map(p => [p.toUpperCase(), duration(data.percentiles[p]), "n = " + data.sample_count])
      ]);
      const status = el("div", {class: "controls"}, Object.entries(data.counts).map(([key, count]) =>
        link(queryURL("requests", {...window, status: key}), label(key) + " " + count)));
      const buckets = data.buckets;
      const total = (bucket) => Object.values(bucket.counts ?? {}).reduce((n, x) => n + x, 0);
      const failure = (bucket) => total(bucket) - (bucket.counts?.success ?? 0);
      function series(keys, description) {
        if (!buckets.length) return empty("该时间窗暂无观测");
        const maxValue = Math.max(1, ...buckets.flatMap(bucket => keys.map(key => key(bucket) ?? 0)));
        return el("div", {class: "graph", "aria-label": description}, buckets.map(bucket => {
          const hint = formatTime(bucket.at_us) + " · " + (bucket.counts ? Object.entries(bucket.counts)
            .map(([k,v]) => label(k) + " " + v).join("，") || "0 条" : "未采到");
          const bars = keys.map((key, index) => key(bucket) == null ? null :
            el("meter", {min: 0, max: maxValue, value: key(bucket), class: index ? "secondary" : null}));
          const text = description === "分段 P95" && bucket.p95_ms != null ? hint + " · P95 " + duration(bucket.p95_ms) : hint;
          return el("a", {title: text, "aria-label": text, href: queryURL("requests", {
            from_us: bucket.at_us, to_us: Math.min(data.to_us, bucket.at_us + data.bucket_us)
          })}, bucket.counts ? bars : null);
        }));
      }
      const graph = series([total, failure], "请求量和未成功数");
      const latency = series([bucket => bucket.p95_ms], "分段 P95");
      const resource = latest && metrics(Object.entries(latest.load).filter(([key]) => LABELS[key]).map(([key, value]) =>
        [label(key), value == null ? null : key === "cpu_percent" ? value.toFixed(1) + "%" :
          key === "rss_bytes" ? (value / 1048576).toFixed(1) + " MiB" : value]));
      const warmup = latest?.load?.warmup;
      const warmupStatus = warmup && metrics([
        ["预热状态", ({disabled: "已关闭", warming: "正在预热", ready: "可检索",
          empty: "暂无活动索引", failed: "预热失败", stopping: "正在停止"})[warmup.state]],
        ["当前阶段", ({index: "索引", slots: "检索槽"})[warmup.stage]],
        ["检索槽", warmup.slots_ready + " / " + warmup.slots_total],
        ["建议重试", warmup.retry_after_seconds == null ? null : Math.ceil(warmup.retry_after_seconds / 60) + " 分钟后"],
        ["诊断码", warmup.cause_code]
      ]);
      const settings = latest && el("details", {class: "details"}, el("summary", {}, "本实例生效参数"),
        el("pre", {}, JSON.stringify(latest.settings, null, 2)));
      content.replaceChildren(stats, status, panel("请求量与未成功数", graph), panel("分段 P95 耗时", latency),
        panel("当前负载", resource ?? empty("暂无数据"), warmupStatus, settings),
        panel("慢请求与失败请求", data.slow.length ? rows(data.slow) : empty("该时间窗暂无记录")));
    } catch (error) {
      if (error.name !== "AbortError") message.replaceChildren(errorMessage(error));
    }
  }
  refresh.onclick = load;
  await load();
}

async function records() {
  const archived = filters.get("mode") === "history";
  const params = Object.fromEntries(filters);
  delete params.mode;
  const exact = el("input", {name: "request_id", value: filters.get("request_id") || "", placeholder: "请求 ID", "aria-label": "请求 ID"});
  const task = el("input", {name: "task_id", value: filters.get("task_id") || "", placeholder: "任务 ID", "aria-label": "任务 ID"});
  const states = archived ? ["completed","failed","timed_out","cancelled","running","interrupted"] :
    ["success","timeout","rejected","cancelled","failed","unfinished"];
  const status = el("select", {name: "status", "aria-label": "请求状态"},
    options([["", "全部状态"], ...states.map(s => [s, label(s)])], filters.get("status") || ""));
  const sort = archived ? null : el("select", {name: "sort", "aria-label": "排序"},
    options([["recent","最新优先"], ["slow","最慢优先"]], filters.get("sort") || "recent"));
  const slow = archived ? null : el("input", {type: "number", min: "0", name: "min_ms", value: filters.get("min_ms"),
    placeholder: "耗时下限（ms）", "aria-label": "耗时下限"});
  const form = el("form", {class: "controls"}, exact, task, status, sort, slow, el("button", {}, "筛选"));
  form.onsubmit = (event) => {
    event.preventDefault();
    const search = new URLSearchParams(new FormData(form));
    for (const key of ["from_us", "to_us", "mode"]) if (filters.has(key)) search.set(key, filters.get(key));
    for (const [key, val] of [...search]) if (!val) search.delete(key);
    location.search = search;
  };
  const window = filters.has("from_us") ? el("p", {class: "meta"}, formatTime(+filters.get("from_us")) + " 至 " +
    formatTime(+filters.get("to_us")), " · ", link(archived ? "/requests?mode=history" : "/requests", "清除筛选")) : null;
  const list = el("div", {class: "panel"});
  main.append(el("div", {class: "heading"}, el("h1", {}, "请求记录"),
    el("div", {class: "controls"}, link("/requests", "在线请求"), link("/requests?mode=history", "历史 Trace"))), window, form, list);
  const data = await read(api(archived ? "traces" : "requests", params));
  list.append(data.items.length ? rows(data.items, archived) : empty("暂无符合条件的记录"));
  if (data.next_cursor) main.append(el("p", {class: "pager"}, link(queryURL("requests", {
    ...params, from_us: data.from_us, to_us: data.to_us,
    mode: archived ? "history" : null, cursor: data.next_cursor
  }), "下一页")));
}

function lazyPayload(taskID, ref, title = label(ref.role)) {
  const control = el("details", {class: "details"}, el("summary", {}, title));
  const text = el("pre");
  const more = el("button", {type: "button"}, "继续读取");
  control.append(text);
  let cursor = 0;
  async function load() {
    more.remove();
    try {
      const url = "traces/" + [taskID, "events", ref.event_id, "payloads", ref.role, ref.ordinal].map(enc).join("/");
      const data = await read(api(url, {cursor}));
      text.append(data.text);
      cursor = data.next_cursor;
      if (cursor != null) control.append(more);
    } catch (error) {
      control.append(errorMessage(error));
      control.append(more);
    }
  }
  more.onclick = load;
  control.addEventListener("toggle", function first() {
    if (control.open) {
      control.removeEventListener("toggle", first);
      load();
    }
  });
  return control;
}

async function detail(archived) {
  const identity = decodeURIComponent(path[1]);
  const request = archived ? null : await read(api("requests/" + enc(identity)));
  const taskID = request?.task_id ?? (archived ? identity : null);
  const tracePart = "traces/" + enc(taskID);
  const data = taskID ? await read(api(tracePart)).catch(error => ({error, events: []})) : {events: []};
  const events = [...data.events];
  let after = data.next_cursor;
  const prior = document.referrer && new URL(document.referrer);
  const back = prior?.origin === location.origin && prior.pathname === "/requests" ? prior.href :
    archived ? "/requests?mode=history" : "/requests";
  const breadcrumbs = el("p", {class: "meta"}, link(back, "‹ 返回请求记录"));
  const copied = el("button", {type: "button"}, "复制任务 ID");
  copied.onclick = async () => {
    try { await navigator.clipboard.writeText(taskID); copied.textContent = "已复制"; }
    catch { copied.textContent = "请在标题下手动复制"; }
  };
  main.append(breadcrumbs, el("div", {class: "heading"}, el("h1", {}, "查证详情"), taskID && copied),
    el("p", {class: "meta code"}, [request?.request_id && "请求 " + request.request_id,
      taskID && "任务 " + taskID, data.revision != null && "revision " + data.revision].filter(Boolean).join("  ·  ")),
    metrics([
      ["MCP 结果", request && label(request.status ?? "unfinished")],
      ["Agent 终态", data.run_status && label(data.run_status)],
      ["归档", label(data.archive_status ?? request?.archive_current ?? request?.archive_status ?? "unavailable")],
      ["Agent 耗时", data.summary?.elapsed_seconds == null ? null : duration(data.summary.elapsed_seconds * 1000)],
      ["模型调用", data.summary?.model_calls], ["工具尝试", data.summary?.tool_calls],
      ["占用工具预算", data.summary?.tool_budget_used]
    ]));
  if (data.error || !taskID) {
    main.append(data.error ? errorMessage(data.error) : empty("该请求暂无关联任务"));
    return;
  }
  const tree = el("div", {class: "tree"});
  const output = el("div", {class: "stack"});
  const right = el("div", {class: "stack"}, output);
  const sections = el("section", {class: "panel"});
  main.append(el("div", {class: "split"}, panel("调用轨迹", tree), el("div", {class: "stack"}, right, sections)));
  let controller;
  let selected = filters.get("event");
  async function loadMoreEvents() {
    const page = await read(api(tracePart, {cursor: after}));
    events.push(...page.events);
    after = page.next_cursor;
  }
  function displayPayloads() {
    const top = data.pinned ?? events.filter(e => ["task_start","task_finish"].includes(e.kind));
    sections.replaceChildren(...top.flatMap(event => event.refs.filter(ref =>
      ["question", "attachment", "result", "request"].includes(ref.role)).map(ref => lazyPayload(taskID, ref))));
  }
  function drawTree() {
    const known = new Set(events.map(e => e.event_id));
    const children = new Map();
    for (const event of events) {
      const parent = known.has(event.parent_id) ? event.parent_id : null;
      children.set(parent, [...(children.get(parent) || []), event]);
    }
    function branch(parent) {
      return el("ul", {}, (children.get(parent) || []).map((event) => {
        const seq = events.filter(e => e.kind === event.kind && e.seq <= event.seq).length;
        const control = el("button", {type: "button", "aria-pressed": String(event.event_id === selected)},
          (event.data?.tool || event.data?.name || label(event.kind)) + " · " + seq, " ", pill(event.state));
        control.onclick = () => {
          tree.querySelector("[aria-pressed=true]")?.setAttribute("aria-pressed", "false");
          control.setAttribute("aria-pressed", "true");
          select(event);
        };
        return el("li", {}, control, children.has(event.event_id) && branch(event.event_id));
      }));
    }
    tree.replaceChildren(branch(null));
    if (after != null) {
      const more = el("button", {type: "button", class: "pager"}, "更多调用");
      more.onclick = async () => {
        more.disabled = true;
        try {
          await loadMoreEvents();
          drawTree();
          displayPayloads();
        } catch (error) { tree.append(errorMessage(error)); }
        finally { more.disabled = false; }
      };
      tree.append(more);
    }
  }
  async function select(event) {
    selected = event.event_id;
    const url = new URL(location.href);
    url.searchParams.set("event", selected);
    history.replaceState(null, "", url);
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    const heading = label(event.kind);
    const attrs = event.data && Object.keys(event.data).length ? el("details", {class: "details"},
      el("summary", {}, "事件数据"), el("pre", {}, JSON.stringify(event.data, null, 2))) : null;
    output.replaceChildren(panel(heading, attrs, event.refs.map(ref => lazyPayload(taskID, ref))));
    if (event.kind !== "search_start") return;
    const view = el("div");
    const selector = el("select", {"aria-label": "定位字段"},
      options([["chunk_id","知识块 ID"], ["document_id","文档 ID"], ["source_path","历史文件路径"]], "chunk_id"));
    const input = el("input", {"aria-label": "候选定位值", placeholder: "例如 unit-…"});
    const form = el("form", {class: "controls details"}, selector, input, el("button", {}, "定位"));
    const rank = el("div");
    let lookup;
    async function loadRank(params) {
      lookup?.abort();
      lookup = new AbortController();
      try {
        const data = await read(api(tracePart + "/searches/" + enc(event.event_id) + "/ranks", params),
          AbortSignal.any([signal, lookup.signal]));
        rank.replaceChildren(tables(data.items.map(r => label(r.kind)), [data.items.map(r =>
          el("div", {class: "rank " + r.kind}, ["skipped","unrecorded","failed","cancelled"].includes(r.state) ? label(r.state) :
            Object.keys(params).length ? (r.rank == null ? "未出现" : "#" + r.rank) : r.archived_rows + " 条"))]));
        return data.items;
      } catch (error) { if (error.name !== "AbortError") rank.replaceChildren(errorMessage(error)); }
    }
    form.onsubmit = (event) => {
      event.preventDefault();
      loadRank(input.value ? {[selector.value]: input.value} : {});
    };
    output.prepend(panel("候选与证据", form, rank, view));
    const stages = await loadRank({});
    if (signal.aborted || !stages) return;
    for (const stage of stages.filter(e => e.event_id)) {
      const section = el("details", {class: "details"}, el("summary", {}, label(stage.kind) + " · " + label(stage.state)));
      async function page(cursor = null) {
        try {
          const result = await read(api(tracePart + "/stages/" + enc(stage.event_id), {cursor}), signal);
          section.append(result.items.length ? tables(["排名", "历史文档", "知识块", "原文"], result.items.map(row => [
            "#" + row.rank, row.source_path + (row.location?.line_start ? " · 第 " + row.location.line_start + " 行" : ""), row.chunk_id, lazyPayload(taskID, {event_id: stage.event_id, role: "chunk_body", ordinal: row.rank}, "查看当时原文")
          ])) : empty("暂无候选快照"));
          if (result.next_cursor != null) {
            const button = el("button", {type: "button"}, "更多候选");
            button.onclick = () => { button.remove(); page(result.next_cursor); };
            section.append(button);
          }
        } catch (error) { if (error.name !== "AbortError") section.append(errorMessage(error)); }
      }
      section.addEventListener("toggle", function first() {
        if (section.open) { section.removeEventListener("toggle", first); page(); }
      });
      view.append(section);
    }
  }
  let requested = selected ? events.find(event => event.event_id === selected) : null;
  while (selected && !requested && after != null) {
    await loadMoreEvents();
    requested = events.find(event => event.event_id === selected);
  }
  const initial = requested ?? events.find(e => e.kind === "search_start") ?? events[0];
  selected = initial?.event_id;
  drawTree();
  displayPayloads();
  if (initial) await select(initial);
}

async function boot() {
  const active = document.querySelector(path.length ? "#nav-requests" : "#nav-overview");
  active.setAttribute("aria-current", "page");
  main.replaceChildren();
  try {
    if (path.length > 1) await detail(path[0] === "traces");
    else if (path.length) await records();
    else await overview();
  } catch (error) { main.append(errorMessage(error)); }
  finally { main.setAttribute("aria-busy", "false"); }
}
boot();
