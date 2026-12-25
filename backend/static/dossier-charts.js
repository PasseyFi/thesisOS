(function () {
  var COLORS = ["#60A5FA", "#34D399", "#FBBF24", "#F87171", "#9AA3B2"];
  var roots = [];

  function cssVar(name, fallback) {
    var value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return value || fallback;
  }

  function mergeSeries(seriesList) {
    var byDate = {};
    (seriesList || []).forEach(function (series) {
      (series.points || []).forEach(function (point) {
        var row = byDate[point.date] || { date: point.date };
        row[series.ticker] = point.value;
        byDate[point.date] = row;
      });
    });
    return Object.keys(byDate)
      .sort()
      .map(function (date) {
        return byDate[date];
      });
  }

  function renderLegend(legendId, seriesList) {
    var legend = document.getElementById(legendId);
    if (!legend) return;
    legend.innerHTML = "";
    (seriesList || []).forEach(function (series, index) {
      var item = document.createElement("p");
      item.className = "mono chart-legend-item";
      var label = document.createElement("span");
      label.style.color = COLORS[index % COLORS.length];
      label.textContent = series.label || series.ticker;
      item.appendChild(label);
      if (series.last != null) {
        item.appendChild(document.createTextNode(" " + Number(series.last).toFixed(2)));
      }
      legend.appendChild(item);
    });
  }

  function ChartPanel(props) {
    var React = window.React;
    var Recharts = window.Recharts;
    var data = mergeSeries(props.seriesList);
    if (!data.length) {
      return React.createElement("p", { className: "meta" }, "No chart data.");
    }
    var ink = cssVar("--ink", "#0a0a0a");
    var muted = cssVar("--muted", "#737373");
    var line = cssVar("--line", "#e5e5e5");
    var surface = cssVar("--surface", "#ffffff");
    var amber = cssVar("--amber", "#b45309");
    var children = [
      React.createElement(Recharts.CartesianGrid, {
        key: "grid",
        stroke: line,
        vertical: false,
      }),
      React.createElement(Recharts.XAxis, {
        key: "x",
        dataKey: "date",
        tick: { fontSize: 10, fontFamily: "Geist Mono, ui-monospace, monospace", fill: muted },
        minTickGap: 28,
      }),
      React.createElement(Recharts.YAxis, {
        key: "y",
        tick: { fontSize: 10, fontFamily: "Geist Mono, ui-monospace, monospace", fill: muted },
        width: 44,
        domain: ["auto", "auto"],
      }),
      React.createElement(Recharts.Tooltip, {
        key: "tooltip",
        contentStyle: {
          background: surface,
          border: "1px solid " + line,
          color: ink,
          fontFamily: "Geist Mono, ui-monospace, monospace",
          fontSize: 12,
        },
      }),
    ];
    (props.seriesList || []).forEach(function (series, index) {
      children.push(
        React.createElement(Recharts.Line, {
          key: series.ticker,
          type: "monotone",
          dataKey: series.ticker,
          name: series.label || series.ticker,
          stroke: COLORS[index % COLORS.length],
          dot: false,
          strokeWidth: 1.6,
          connectNulls: true,
        })
      );
    });
    if (props.threshold != null) {
      children.push(
        React.createElement(Recharts.ReferenceLine, {
          key: "threshold",
          y: props.threshold,
          stroke: amber,
          strokeDasharray: "4 4",
        })
      );
    }
    return React.createElement(
      Recharts.ResponsiveContainer,
      { width: "100%", height: "100%" },
      React.createElement(
        Recharts.LineChart,
        { data: data, margin: { top: 8, right: 12, left: 0, bottom: 0 } },
        children
      )
    );
  }

  function mountChart(chartId, seriesList, threshold) {
    var host = document.getElementById(chartId);
    if (!host) return;
    if (!seriesList || !seriesList.length) {
      host.innerHTML = "<p class='meta'>No chart data.</p>";
      renderLegend(chartId + "-legend", []);
      return;
    }
    var root = window.ReactDOM.createRoot(host);
    roots.push(root);
    root.render(
      window.React.createElement(ChartPanel, {
        seriesList: seriesList,
        threshold: threshold,
      })
    );
    renderLegend(chartId + "-legend", seriesList);
  }

  function mountAll() {
    var payloadNode = document.getElementById("thesis-charts");
    if (!payloadNode || !window.React || !window.ReactDOM || !window.Recharts) return;
    var payload = {};
    try {
      payload = JSON.parse(payloadNode.textContent || "{}");
    } catch (err) {
      return;
    }
    roots.forEach(function (root) {
      try {
        root.unmount();
      } catch (err) {}
    });
    roots = [];
    var context = payload.context || null;
    mountChart("chart-context", context ? context.series : [], context ? context.threshold : null);
    mountChart("chart-legs", payload.legs || [], null);
  }

  function loadScript(src) {
    return new Promise(function (resolve, reject) {
      var script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  function loadFirst(urls) {
    return urls.reduce(function (chain, url) {
      return chain.catch(function () {
        return loadScript(url);
      });
    }, Promise.reject());
  }

  function boot() {
    var packs = [
      ["/static/vendor/react.production.min.js", "https://cdn.jsdelivr.net/npm/react@18.3.1/umd/react.production.min.js"],
      [
        "/static/vendor/react-dom.production.min.js",
        "https://cdn.jsdelivr.net/npm/react-dom@18.3.1/umd/react-dom.production.min.js",
      ],
      ["/static/vendor/prop-types.min.js", "https://cdn.jsdelivr.net/npm/prop-types@15.8.1/prop-types.min.js"],
      ["/static/vendor/Recharts.min.js", "https://cdn.jsdelivr.net/npm/recharts@2.15.4/umd/Recharts.min.js"],
    ];
    packs
      .reduce(function (chain, urls) {
        return chain.then(function () {
          return loadFirst(urls);
        });
      }, Promise.resolve())
      .then(function () {
        mountAll();
        var observer = new MutationObserver(function () {
          mountAll();
        });
        observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
      })
      .catch(function () {
        ["chart-context", "chart-legs"].forEach(function (chartId) {
          var host = document.getElementById(chartId);
          if (host) host.innerHTML = "<p class='meta'>Chart library failed to load.</p>";
        });
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
