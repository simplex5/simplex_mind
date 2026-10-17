/* @ds-bundle: {"format":4,"namespace":"SimplexMindDesignSystem_857029","components":[{"name":"LogStream","sourcePath":"components/app/LogStream.jsx"},{"name":"SideNav","sourcePath":"components/app/SideNav.jsx"},{"name":"Badge","sourcePath":"components/core/Badge.jsx"},{"name":"Button","sourcePath":"components/core/Button.jsx"},{"name":"Card","sourcePath":"components/core/Card.jsx"},{"name":"IconButton","sourcePath":"components/core/IconButton.jsx"},{"name":"Pictogram","sourcePath":"components/core/Pictogram.jsx"},{"name":"Tag","sourcePath":"components/core/Tag.jsx"},{"name":"Meter","sourcePath":"components/data/Meter.jsx"},{"name":"SpecTable","sourcePath":"components/data/SpecTable.jsx"},{"name":"StatReadout","sourcePath":"components/data/StatReadout.jsx"},{"name":"Dialog","sourcePath":"components/feedback/Dialog.jsx"},{"name":"Toast","sourcePath":"components/feedback/Toast.jsx"},{"name":"Tooltip","sourcePath":"components/feedback/Tooltip.jsx"},{"name":"Checkbox","sourcePath":"components/forms/Checkbox.jsx"},{"name":"Input","sourcePath":"components/forms/Input.jsx"},{"name":"Radio","sourcePath":"components/forms/Radio.jsx"},{"name":"Select","sourcePath":"components/forms/Select.jsx"},{"name":"Switch","sourcePath":"components/forms/Switch.jsx"},{"name":"DimLabel","sourcePath":"components/iso/DimLabel.jsx"},{"name":"IsoRack","sourcePath":"components/iso/IsoRack.jsx"},{"name":"IsoUnit","sourcePath":"components/iso/IsoUnit.jsx"},{"name":"Tabs","sourcePath":"components/navigation/Tabs.jsx"}],"sourceHashes":{"components/app/LogStream.jsx":"4c1d9d7c4931","components/app/SideNav.jsx":"d6d66b28c142","components/core/Badge.jsx":"1ec4c90035f4","components/core/Button.jsx":"01ff48c10731","components/core/Card.jsx":"7e01aacdd753","components/core/IconButton.jsx":"ef0f928d3cc6","components/core/Pictogram.jsx":"e7ed0349aee1","components/core/Tag.jsx":"2d9f23b1634b","components/data/Meter.jsx":"7d70251a3328","components/data/SpecTable.jsx":"01109b7e90b8","components/data/StatReadout.jsx":"8130ff9735ea","components/feedback/Dialog.jsx":"ebd6db395bc8","components/feedback/Toast.jsx":"39b1d5e6c6ca","components/feedback/Tooltip.jsx":"22e2b56e583a","components/forms/Checkbox.jsx":"9b946ee0c040","components/forms/Input.jsx":"611496ff4181","components/forms/Radio.jsx":"d3e14ca01a70","components/forms/Select.jsx":"fd408f985101","components/forms/Switch.jsx":"1f643f55dcb4","components/iso/DimLabel.jsx":"430c398f3c38","components/iso/IsoRack.jsx":"44d4df73fe37","components/iso/IsoUnit.jsx":"c661dec45b58","components/navigation/Tabs.jsx":"afdb0405ea75","ui_kits/dashboard/IssueExtras.jsx":"c1e9bd7dbcd4","ui_kits/dashboard/MemoryScreen.jsx":"ba9bf359878d","ui_kits/dashboard/OverviewScreen.jsx":"27ec21426704","ui_kits/dashboard/ReviewChecklist.jsx":"92769827bb68","ui_kits/dashboard/ReviewIssues.jsx":"d257b77ca5f6","ui_kits/dashboard/ReviewLibrary.jsx":"f60696cae56e","ui_kits/dashboard/ReviewScreen.jsx":"f69be71d1d08","ui_kits/dashboard/ReviewVerify.jsx":"03e30a3578cd","ui_kits/dashboard/SessionScreen.jsx":"8902e33ad10e","ui_kits/dashboard/Shell.jsx":"937434e0e9d4","ui_kits/dashboard/WorkspaceScreens.jsx":"a4d2c34763c2","ui_kits/dashboard/data.js":"f0d31308cdfc","ui_kits/dashboard/featureData.js":"8a80cb34a2d1","ui_kits/dashboard/reviewData.js":"ed8ef3f2fb0e"},"inlinedExternals":[],"unexposedExports":[{"name":"isoProject","sourcePath":"components/iso/IsoUnit.jsx"}]} */

(() => {

const __ds_ns = (window.SimplexMindDesignSystem_857029 = window.SimplexMindDesignSystem_857029 || {});

const __ds_scope = {};

(__ds_ns.__errors = __ds_ns.__errors || []);

// components/app/LogStream.jsx
try { (() => {
const spxLogCss = `
.spx-log{font-family:var(--font-mono);font-size:12.5px;line-height:1.6;background:transparent;color:var(--text-body);border:2px solid var(--border-default);overflow:auto}
.spx-log--inverse{background:var(--inverse-surface);color:var(--inverse-text);border-color:var(--border-hair)}
.spx-log__row{display:grid;grid-template-columns:64px 56px minmax(0,1fr);gap:12px;padding:3px 14px;border-bottom:1px dashed var(--line-hair)}
.spx-log--inverse .spx-log__row{border-bottom-color:rgba(245,243,238,0.08)}
.spx-log__row:last-child{border-bottom:0}
.spx-log__t{color:var(--text-faint)}
.spx-log--inverse .spx-log__t{color:var(--inverse-muted)}
.spx-log__k{font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;padding-top:2px}
.spx-log__m{white-space:pre-wrap;word-break:break-word}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-log-css")) {
  const s = document.createElement("style");
  s.id = "spx-log-css";
  s.textContent = spxLogCss;
  document.head.appendChild(s);
}
const spxLogTones = {
  user: "var(--accent)",
  agent: "inherit",
  tool: "var(--lavender)",
  ok: "var(--ok)",
  warn: "var(--warn)",
  error: "var(--danger)"
};
function LogStream({
  lines = [],
  inverse = false,
  style,
  className = ""
}) {
  return /*#__PURE__*/React.createElement("div", {
    className: `spx-log ${inverse ? "spx-log--inverse" : ""} ${className}`,
    style: style
  }, lines.map((l, i) => /*#__PURE__*/React.createElement("div", {
    key: i,
    className: "spx-log__row"
  }, /*#__PURE__*/React.createElement("span", {
    className: "spx-log__t"
  }, l.time), /*#__PURE__*/React.createElement("span", {
    className: "spx-log__k",
    style: {
      color: spxLogTones[l.kind || "agent"]
    }
  }, l.kind || "agent"), /*#__PURE__*/React.createElement("span", {
    className: "spx-log__m",
    style: l.kind === "error" ? {
      color: "var(--danger)"
    } : undefined
  }, l.text))));
}
Object.assign(__ds_scope, { LogStream });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/app/LogStream.jsx", error: String((e && e.message) || e) }); }

// components/app/SideNav.jsx
try { (() => {
const spxSideNavCss = `
.spx-sidenav{display:flex;flex-direction:column;width:232px;height:100%;background:var(--surface-page);border-right:2px solid var(--border-default);box-sizing:border-box}
.spx-sidenav__head{display:flex;align-items:center;gap:10px;height:52px;padding:0 16px;border-bottom:2px solid var(--border-default)}
.spx-sidenav__mark{width:26px;height:26px;box-sizing:border-box;border:2px solid var(--phosphor);display:grid;place-items:center;font-family:var(--font-display);font-size:22px;line-height:1;color:var(--phosphor)}
.spx-sidenav__name{font-family:var(--font-display);font-size:26px;line-height:1;color:var(--phosphor);text-transform:uppercase}
.spx-sidenav__body{flex:1;overflow:auto;padding:8px 0}
.spx-sidenav__sec{padding:14px 16px 4px;font-family:var(--font-display);font-size:19px;line-height:1.1;letter-spacing:0.02em;text-transform:uppercase;color:var(--text-label)}
.spx-sidenav__item{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:10px;width:100%;height:32px;padding:0 16px;cursor:pointer;font-size:13px;color:var(--text-body);border-left:3px solid transparent;transition:color var(--dur-fast),background var(--dur-fast)}
.spx-sidenav__item svg{flex:none;color:var(--lavender)}
.spx-sidenav__item:hover{color:var(--text-bright);background:var(--surface-hover)}
.spx-sidenav__item:focus-visible{outline:2px solid var(--focus-ring);outline-offset:-2px}
.spx-sidenav__item--active{color:var(--phosphor);font-weight:500;border-left-color:var(--phosphor);background:var(--surface-hover)}
.spx-sidenav__item--active svg{color:var(--phosphor)}
.spx-sidenav__count{margin-left:auto;font-family:var(--font-mono);font-size:10.5px;color:var(--text-faint)}
.spx-sidenav__foot{border-top:1px solid var(--border-soft);padding:12px 16px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-sidenav-css")) {
  const s = document.createElement("style");
  s.id = "spx-sidenav-css";
  s.textContent = spxSideNavCss;
  document.head.appendChild(s);
}
function SideNav({
  brand = "simplex_mind",
  sections = [],
  value,
  onChange,
  footer,
  style,
  className = ""
}) {
  return /*#__PURE__*/React.createElement("nav", {
    className: `spx-sidenav ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("div", {
    className: "spx-sidenav__head"
  }, /*#__PURE__*/React.createElement("span", {
    className: "spx-sidenav__mark"
  }, "S"), /*#__PURE__*/React.createElement("span", {
    className: "spx-sidenav__name"
  }, brand)), /*#__PURE__*/React.createElement("div", {
    className: "spx-sidenav__body"
  }, sections.map((sec, i) => /*#__PURE__*/React.createElement("div", {
    key: i
  }, sec.title && /*#__PURE__*/React.createElement("div", {
    className: "spx-sidenav__sec"
  }, sec.title), sec.items.map(it => /*#__PURE__*/React.createElement("button", {
    key: it.value,
    className: `spx-sidenav__item ${value === it.value ? "spx-sidenav__item--active" : ""}`,
    onClick: () => onChange && onChange(it.value)
  }, it.icon, /*#__PURE__*/React.createElement("span", null, it.label), it.count !== undefined && /*#__PURE__*/React.createElement("span", {
    className: "spx-sidenav__count"
  }, it.count)))))), footer && /*#__PURE__*/React.createElement("div", {
    className: "spx-sidenav__foot"
  }, footer));
}
Object.assign(__ds_scope, { SideNav });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/app/SideNav.jsx", error: String((e && e.message) || e) }); }

// components/core/Badge.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxBadgeCss = `
.spx-badge{display:inline-flex;align-items:center;gap:5px;height:20px;padding:0 7px;font-family:var(--font-mono);font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;border:1px solid currentColor;border-radius:var(--radius-0);white-space:nowrap}
.spx-badge__dot{width:6px;height:6px;background:currentColor}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-badge-css")) {
  const s = document.createElement("style");
  s.id = "spx-badge-css";
  s.textContent = spxBadgeCss;
  document.head.appendChild(s);
}
const spxBadgeTones = {
  neutral: {
    color: "var(--text-muted)",
    background: "transparent"
  },
  ok: {
    color: "var(--ok)",
    background: "var(--ok-soft)"
  },
  warn: {
    color: "var(--warn)",
    background: "var(--warn-soft)"
  },
  danger: {
    color: "var(--danger)",
    background: "var(--danger-soft)"
  },
  accent: {
    color: "var(--accent)",
    background: "var(--accent-soft)"
  },
  ink: {
    color: "var(--screen)",
    background: "var(--phosphor)",
    borderColor: "var(--phosphor)"
  },
  purple: {
    color: "var(--text-bright)",
    background: "var(--purple)",
    borderColor: "var(--purple)"
  },
  info: {
    color: "var(--info)",
    background: "var(--info-soft)"
  }
};
function Badge({
  tone = "neutral",
  dot = false,
  children,
  style,
  ...rest
}) {
  return /*#__PURE__*/React.createElement("span", _extends({
    className: "spx-badge",
    style: {
      ...spxBadgeTones[tone],
      ...style
    }
  }, rest), dot && /*#__PURE__*/React.createElement("span", {
    className: "spx-badge__dot"
  }), children);
}
Object.assign(__ds_scope, { Badge });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/Badge.jsx", error: String((e && e.message) || e) }); }

// components/core/Button.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxButtonCss = `
.spx-btn{display:inline-flex;white-space:nowrap;flex:none;align-items:center;justify-content:center;gap:8px;font-family:var(--font-mono);text-transform:uppercase;letter-spacing:var(--tracking-label);font-weight:500;border-radius:0;cursor:pointer;user-select:none;transition:background var(--dur-fast),color var(--dur-fast),border-color var(--dur-fast)}
.spx-btn:focus-visible{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-btn:disabled{opacity:.35;pointer-events:none}
.spx-btn--sm{height:28px;padding:0 10px;font-size:11px}
.spx-btn--md{height:36px;padding:0 16px;font-size:12px}
.spx-btn--lg{height:44px;padding:0 22px;font-size:12.5px}
.spx-btn--primary{background:var(--accent);color:var(--screen);border:2px solid var(--accent)}
.spx-btn--primary:hover{background:var(--text-bright);border-color:var(--text-bright)}
.spx-btn--secondary{background:transparent;color:var(--text-bright);border:2px solid var(--border-default)}
.spx-btn--secondary:hover{background:var(--border-default)}
.spx-btn--ghost{background:transparent;color:var(--text-body);border:2px solid transparent}
.spx-btn--ghost:hover{color:var(--text-bright);border-color:var(--border-soft)}
.spx-btn--danger{background:transparent;color:var(--danger);border:2px solid var(--danger)}
.spx-btn--danger:hover{background:var(--danger);color:var(--screen)}
.spx-btn:active{transform:translate(1px,1px)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-btn-css")) {
  const s = document.createElement("style");
  s.id = "spx-btn-css";
  s.textContent = spxButtonCss;
  document.head.appendChild(s);
}
function Button({
  variant = "primary",
  size = "md",
  icon,
  children,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("button", _extends({
    className: `spx-btn spx-btn--${variant} spx-btn--${size} ${className}`
  }, rest), icon, children);
}
Object.assign(__ds_scope, { Button });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/Button.jsx", error: String((e && e.message) || e) }); }

// components/core/Card.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxCardCss = `
.spx-card{background:transparent;border:2px solid var(--border-default);border-radius:0}
.spx-card--quiet{border:2px solid var(--border-hair)}
.spx-card__label{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 14px 5px;border-bottom:1px solid var(--border-soft);font-family:var(--font-display);font-size:var(--display-sm);font-weight:400;line-height:1.1;letter-spacing:0.02em;text-transform:uppercase;color:var(--text-label)}
.spx-card__body{padding:var(--space-4)}
.spx-card__tb{display:grid;grid-template-columns:1fr auto;border-top:2px solid var(--border-default);font-family:var(--font-mono);font-size:10.5px;letter-spacing:0.06em;color:var(--text-muted);text-transform:uppercase}
.spx-card__tb>div{padding:6px 14px}
.spx-card__tb>div+div{border-left:1px solid var(--border-soft);text-align:right}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-card-css")) {
  const s = document.createElement("style");
  s.id = "spx-card-css";
  s.textContent = spxCardCss;
  document.head.appendChild(s);
}
function Card({
  label,
  labelRight,
  titleBlock,
  quiet = false,
  padded = true,
  children,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("div", _extends({
    className: `spx-card ${quiet ? "spx-card--quiet" : ""} ${className}`
  }, rest), label && /*#__PURE__*/React.createElement("div", {
    className: "spx-card__label"
  }, /*#__PURE__*/React.createElement("span", null, label), labelRight && /*#__PURE__*/React.createElement("span", null, labelRight)), padded ? /*#__PURE__*/React.createElement("div", {
    className: "spx-card__body"
  }, children) : children, titleBlock && /*#__PURE__*/React.createElement("div", {
    className: "spx-card__tb"
  }, /*#__PURE__*/React.createElement("div", null, titleBlock.left), /*#__PURE__*/React.createElement("div", null, titleBlock.right)));
}
Object.assign(__ds_scope, { Card });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/Card.jsx", error: String((e && e.message) || e) }); }

// components/core/IconButton.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxIconBtnCss = `
.spx-iconbtn{display:inline-flex;align-items:center;justify-content:center;background:transparent;color:var(--text-label);border:2px solid var(--border-default);border-radius:var(--radius-0);cursor:pointer;transition:background var(--dur-fast),color var(--dur-fast),transform var(--dur-fast) var(--ease-draft)}
.spx-iconbtn:hover{background:var(--border-default);color:var(--text-bright)}
.spx-iconbtn:active{transform:translate(1px,1px)}
.spx-iconbtn:focus-visible{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-iconbtn:disabled{opacity:.35;pointer-events:none}
.spx-iconbtn--ghost{border-color:transparent;background:transparent}
.spx-iconbtn--ghost:hover{background:transparent;color:var(--phosphor);border-color:var(--border-soft)}
.spx-iconbtn--sm{width:28px;height:28px}.spx-iconbtn--md{width:36px;height:36px}.spx-iconbtn--lg{width:44px;height:44px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-iconbtn-css")) {
  const s = document.createElement("style");
  s.id = "spx-iconbtn-css";
  s.textContent = spxIconBtnCss;
  document.head.appendChild(s);
}
function IconButton({
  variant = "outline",
  size = "md",
  label,
  children,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("button", _extends({
    "aria-label": label,
    title: label,
    className: `spx-iconbtn ${variant === "ghost" ? "spx-iconbtn--ghost" : ""} spx-iconbtn--${size} ${className}`
  }, rest), children);
}
Object.assign(__ds_scope, { IconButton });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/IconButton.jsx", error: String((e && e.message) || e) }); }

// components/core/Pictogram.jsx
try { (() => {
function Pictogram({
  kind = "laptop",
  highlight = false,
  future = false,
  scale = 1,
  style
}) {
  const c = highlight ? "var(--phosphor)" : future ? "var(--purple)" : "var(--lavender)";
  const s = scale >= 2 ? 3 : 2;
  const b = (future ? "dashed " : "solid ") + c;
  const n = v => v * scale;
  const wrap = {
    display: "inline-flex",
    flexDirection: "column",
    alignItems: "center",
    flex: "none",
    ...style
  };
  const box = (w, h, r, extra) => ({
    width: n(w),
    height: n(h),
    border: s + "px " + b,
    borderRadius: r,
    boxSizing: "border-box",
    ...extra
  });
  if (kind === "laptop") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: box(24, 15, 2)
  }), /*#__PURE__*/React.createElement("span", {
    style: {
      width: n(32),
      height: n(3) + (scale >= 2 ? 1 : 0),
      background: future ? "transparent" : c,
      border: future ? "1px dashed " + c : 0,
      boxSizing: "border-box",
      marginTop: 1
    }
  }));
  if (kind === "desktop") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: box(30, 23, 3)
  }));
  if (kind === "gpu") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: box(44, 28, 0, {
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      gap: n(4)
    })
  }, [0, 1, 2].map(i => /*#__PURE__*/React.createElement("span", {
    key: i,
    style: {
      width: n(4),
      height: n(14),
      background: c
    }
  }))));
  if (kind === "rack") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: box(34, 30, 0, {
      display: "flex",
      flexDirection: "column",
      justifyContent: "center",
      gap: n(4),
      padding: "0 " + n(4) + "px"
    })
  }, [0, 1, 2].map(i => /*#__PURE__*/React.createElement("span", {
    key: i,
    style: {
      height: 3,
      background: c
    }
  }))));
  if (kind === "lock") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      width: n(16),
      height: n(9),
      border: s + "px " + b,
      borderBottom: 0,
      borderRadius: n(8) + "px " + n(8) + "px 0 0",
      boxSizing: "border-box"
    }
  }), /*#__PURE__*/React.createElement("span", {
    style: box(26, 15, 0)
  }));
  if (kind === "coin") return /*#__PURE__*/React.createElement("span", {
    style: wrap
  }, /*#__PURE__*/React.createElement("span", {
    style: box(30, 30, "50%", {
      display: "grid",
      placeItems: "center",
      fontFamily: "var(--font-display)",
      fontSize: n(22),
      lineHeight: 1,
      color: c
    })
  }, "$"));
  return null;
}
Object.assign(__ds_scope, { Pictogram });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/Pictogram.jsx", error: String((e && e.message) || e) }); }

// components/core/Tag.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxTagCss = `
.spx-tag{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 8px;font-family:var(--font-mono);font-size:11px;letter-spacing:0.02em;border:0;border-radius:0;background:var(--purple);color:var(--text-bright)}
.spx-tag__x{all:unset;cursor:pointer;line-height:1;font-size:12px;padding:0 1px;color:var(--on-purple-1)}
.spx-tag__x:hover{color:var(--phosphor)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tag-css")) {
  const s = document.createElement("style");
  s.id = "spx-tag-css";
  s.textContent = spxTagCss;
  document.head.appendChild(s);
}
function Tag({
  onRemove,
  children,
  ...rest
}) {
  return /*#__PURE__*/React.createElement("span", _extends({
    className: "spx-tag"
  }, rest), children, onRemove && /*#__PURE__*/React.createElement("button", {
    className: "spx-tag__x",
    "aria-label": "Remove",
    onClick: onRemove
  }, "\xD7"));
}
Object.assign(__ds_scope, { Tag });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/core/Tag.jsx", error: String((e && e.message) || e) }); }

// components/data/Meter.jsx
try { (() => {
const spxMeterCss = `
.spx-meter{display:flex;flex-direction:column;gap:5px}
.spx-meter__head{display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:10.5px;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-meter__track{height:14px;border:2px solid var(--border-default);background:transparent;position:relative}
.spx-meter__fill{position:absolute;inset:0;right:auto;background:repeating-linear-gradient(-45deg,var(--phosphor) 0 3px,transparent 3px 6px);transition:width var(--dur-base) var(--ease-draft)}
.spx-meter__fill--over{background:repeating-linear-gradient(-45deg,var(--danger) 0 3px,transparent 3px 6px)}
.spx-meter__mark{position:absolute;top:-4px;bottom:-4px;width:0;border-left:2px dashed var(--lavender)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-meter-css")) {
  const s = document.createElement("style");
  s.id = "spx-meter-css";
  s.textContent = spxMeterCss;
  document.head.appendChild(s);
}
function Meter({
  label,
  value,
  max,
  unit = "",
  limit,
  style,
  className = ""
}) {
  const over = limit !== undefined && value > limit;
  const pct = Math.min(100, value / max * 100);
  return /*#__PURE__*/React.createElement("div", {
    className: `spx-meter ${className}`,
    style: style
  }, label && /*#__PURE__*/React.createElement("div", {
    className: "spx-meter__head"
  }, /*#__PURE__*/React.createElement("span", null, label), /*#__PURE__*/React.createElement("span", {
    style: over ? {
      color: "var(--danger)"
    } : undefined
  }, value, " / ", max, " ", unit)), /*#__PURE__*/React.createElement("div", {
    className: "spx-meter__track",
    role: "meter",
    "aria-valuenow": value,
    "aria-valuemin": 0,
    "aria-valuemax": max
  }, /*#__PURE__*/React.createElement("div", {
    className: `spx-meter__fill ${over ? "spx-meter__fill--over" : ""}`,
    style: {
      width: `${pct}%`
    }
  }), limit !== undefined && /*#__PURE__*/React.createElement("div", {
    className: "spx-meter__mark",
    style: {
      left: `${limit / max * 100}%`
    },
    title: `Limit ${limit} ${unit}`
  })));
}
Object.assign(__ds_scope, { Meter });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/data/Meter.jsx", error: String((e && e.message) || e) }); }

// components/data/SpecTable.jsx
try { (() => {
const spxSpecCss = `
.spx-spec{width:100%;border-collapse:collapse;font-size:13px}
.spx-spec td{padding:7px 0;border-bottom:1px solid var(--border-hair);vertical-align:baseline}
.spx-spec tr:last-child td{border-bottom:none}
.spx-spec__k{font-family:var(--font-mono);font-size:10.5px;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label);padding-right:16px;white-space:nowrap}
.spx-spec__v{font-family:var(--font-mono);color:var(--text-bright);text-align:right;white-space:nowrap}
.spx-spec__u{color:var(--text-faint);font-size:11px;margin-left:4px;text-transform:uppercase}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-spec-css")) {
  const s = document.createElement("style");
  s.id = "spx-spec-css";
  s.textContent = spxSpecCss;
  document.head.appendChild(s);
}
function SpecTable({
  rows = [],
  style,
  className = ""
}) {
  return /*#__PURE__*/React.createElement("table", {
    className: `spx-spec ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("tbody", null, rows.map((r, i) => /*#__PURE__*/React.createElement("tr", {
    key: i
  }, /*#__PURE__*/React.createElement("td", {
    className: "spx-spec__k"
  }, r.label), /*#__PURE__*/React.createElement("td", {
    className: "spx-spec__v",
    style: r.tone ? {
      color: `var(--${r.tone})`
    } : undefined
  }, r.value, r.unit && /*#__PURE__*/React.createElement("span", {
    className: "spx-spec__u"
  }, r.unit))))));
}
Object.assign(__ds_scope, { SpecTable });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/data/SpecTable.jsx", error: String((e && e.message) || e) }); }

// components/data/StatReadout.jsx
try { (() => {
const spxStatCss = `
.spx-stat{display:flex;flex-direction:column;gap:2px}
.spx-stat__label{font-family:var(--font-mono);font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-stat__value{font-family:var(--font-display);font-weight:400;font-size:var(--display-lg);line-height:0.95;color:var(--phosphor)}
.spx-stat__unit{font-family:var(--font-mono);font-size:12px;font-weight:400;color:var(--text-muted);margin-left:6px;text-transform:uppercase}
.spx-stat__delta{font-family:var(--font-mono);font-size:11px;letter-spacing:0.04em}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-stat-css")) {
  const s = document.createElement("style");
  s.id = "spx-stat-css";
  s.textContent = spxStatCss;
  document.head.appendChild(s);
}
function StatReadout({
  label,
  value,
  unit,
  delta,
  deltaTone = "ok",
  style,
  className = ""
}) {
  return /*#__PURE__*/React.createElement("div", {
    className: `spx-stat ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("span", {
    className: "spx-stat__label"
  }, label), /*#__PURE__*/React.createElement("span", {
    className: "spx-stat__value"
  }, value, unit && /*#__PURE__*/React.createElement("span", {
    className: "spx-stat__unit"
  }, unit)), delta && /*#__PURE__*/React.createElement("span", {
    className: "spx-stat__delta",
    style: {
      color: `var(--${deltaTone})`
    }
  }, delta));
}
Object.assign(__ds_scope, { StatReadout });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/data/StatReadout.jsx", error: String((e && e.message) || e) }); }

// components/feedback/Dialog.jsx
try { (() => {
const spxDialogCss = `
.spx-dialog-scrim{position:fixed;inset:0;background:rgba(16,17,20,0.82);display:flex;align-items:center;justify-content:center;z-index:100}
.spx-dialog{background:var(--screen);border:2px solid var(--lavender);width:min(440px,90vw)}
.spx-dialog__head{display:flex;align-items:center;justify-content:space-between;padding:10px 16px;border-bottom:2px solid var(--border-default)}
.spx-dialog__title{font-family:var(--font-display);font-size:var(--display-sm);font-weight:400;text-transform:uppercase;color:var(--phosphor)}
.spx-dialog__x{all:unset;cursor:pointer;font-size:16px;line-height:1;padding:2px 4px}
.spx-dialog__x:hover{color:var(--phosphor)}
.spx-dialog__body{padding:16px;font-size:13.5px}
.spx-dialog__foot{display:flex;justify-content:flex-end;gap:8px;padding:12px 16px;border-top:1px solid var(--border-soft)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-dialog-css")) {
  const s = document.createElement("style");
  s.id = "spx-dialog-css";
  s.textContent = spxDialogCss;
  document.head.appendChild(s);
}
function Dialog({
  open,
  title,
  onClose,
  footer,
  children,
  inline = false
}) {
  if (!open) return null;
  const panel = /*#__PURE__*/React.createElement("div", {
    className: "spx-dialog",
    role: "dialog",
    "aria-label": typeof title === "string" ? title : undefined
  }, /*#__PURE__*/React.createElement("div", {
    className: "spx-dialog__head"
  }, /*#__PURE__*/React.createElement("span", {
    className: "spx-dialog__title"
  }, title), /*#__PURE__*/React.createElement("button", {
    className: "spx-dialog__x",
    "aria-label": "Close",
    onClick: onClose
  }, "\xD7")), /*#__PURE__*/React.createElement("div", {
    className: "spx-dialog__body"
  }, children), footer && /*#__PURE__*/React.createElement("div", {
    className: "spx-dialog__foot"
  }, footer));
  if (inline) return panel;
  return /*#__PURE__*/React.createElement("div", {
    className: "spx-dialog-scrim",
    onClick: e => {
      if (e.target === e.currentTarget && onClose) onClose();
    }
  }, panel);
}
Object.assign(__ds_scope, { Dialog });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/feedback/Dialog.jsx", error: String((e && e.message) || e) }); }

// components/feedback/Toast.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxToastCss = `
.spx-toast{display:flex;align-items:center;gap:10px;min-height:40px;padding:8px 14px;background:var(--void);color:var(--text-bright);border:2px solid var(--border-default);font-family:var(--font-mono);font-size:12px;letter-spacing:0.04em}
.spx-toast__dot{width:8px;height:8px;flex:none}
.spx-toast__x{all:unset;cursor:pointer;margin-left:auto;font-size:14px;line-height:1;color:var(--inverse-muted)}
.spx-toast__x:hover{color:var(--phosphor)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-toast-css")) {
  const s = document.createElement("style");
  s.id = "spx-toast-css";
  s.textContent = spxToastCss;
  document.head.appendChild(s);
}
const spxToastDots = {
  info: "var(--paper-1)",
  ok: "#6fbf8e",
  warn: "#e2b64d",
  danger: "#e86a54"
};
function Toast({
  kind = "info",
  onDismiss,
  children,
  style,
  ...rest
}) {
  return /*#__PURE__*/React.createElement("div", _extends({
    className: "spx-toast",
    role: "status",
    style: style
  }, rest), /*#__PURE__*/React.createElement("span", {
    className: "spx-toast__dot",
    style: {
      background: spxToastDots[kind]
    }
  }), /*#__PURE__*/React.createElement("span", null, children), onDismiss && /*#__PURE__*/React.createElement("button", {
    className: "spx-toast__x",
    "aria-label": "Dismiss",
    onClick: onDismiss
  }, "\xD7"));
}
Object.assign(__ds_scope, { Toast });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/feedback/Toast.jsx", error: String((e && e.message) || e) }); }

// components/feedback/Tooltip.jsx
try { (() => {
const spxTooltipCss = `
.spx-tip{position:relative;display:inline-flex}
.spx-tip__bubble{position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%);background:var(--purple);color:var(--text-bright);padding:4px 8px;font-family:var(--font-mono);font-size:10.5px;letter-spacing:0.06em;text-transform:uppercase;white-space:nowrap;opacity:0;pointer-events:none;transition:opacity var(--dur-fast);z-index:50}
.spx-tip__bubble::after{content:"";position:absolute;top:100%;left:50%;transform:translateX(-50%);border:4px solid transparent;border-top-color:var(--purple)}
.spx-tip:hover .spx-tip__bubble,.spx-tip:focus-within .spx-tip__bubble{opacity:1}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tip-css")) {
  const s = document.createElement("style");
  s.id = "spx-tip-css";
  s.textContent = spxTooltipCss;
  document.head.appendChild(s);
}
function Tooltip({
  label,
  children,
  style
}) {
  return /*#__PURE__*/React.createElement("span", {
    className: "spx-tip",
    style: style
  }, children, /*#__PURE__*/React.createElement("span", {
    className: "spx-tip__bubble",
    role: "tooltip"
  }, label));
}
Object.assign(__ds_scope, { Tooltip });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/feedback/Tooltip.jsx", error: String((e && e.message) || e) }); }

// components/forms/Checkbox.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxCheckCss = `
.spx-check{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-check input{position:absolute;opacity:0;width:0;height:0}
.spx-check__box{width:16px;height:16px;flex:none;border:2px solid var(--border-default);background:transparent;display:flex;align-items:center;justify-content:center;transition:background var(--dur-fast)}
.spx-check__box svg{opacity:0;transition:opacity var(--dur-fast)}
.spx-check input:checked+.spx-check__box{background:var(--phosphor);border-color:var(--phosphor)}
.spx-check input:checked+.spx-check__box svg{opacity:1}
.spx-check input:focus-visible+.spx-check__box{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-check--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-check-css")) {
  const s = document.createElement("style");
  s.id = "spx-check-css";
  s.textContent = spxCheckCss;
  document.head.appendChild(s);
}
function Checkbox({
  label,
  disabled,
  style,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("label", {
    className: `spx-check ${disabled ? "spx-check--disabled" : ""} ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("input", _extends({
    type: "checkbox",
    disabled: disabled
  }, rest)), /*#__PURE__*/React.createElement("span", {
    className: "spx-check__box"
  }, /*#__PURE__*/React.createElement("svg", {
    width: "10",
    height: "10",
    viewBox: "0 0 10 10",
    fill: "none",
    stroke: "var(--paper-1)",
    strokeWidth: "1.8"
  }, /*#__PURE__*/React.createElement("path", {
    d: "M1.5 5.5 4 8l4.5-6"
  }))), label && /*#__PURE__*/React.createElement("span", null, label));
}
Object.assign(__ds_scope, { Checkbox });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/forms/Checkbox.jsx", error: String((e && e.message) || e) }); }

// components/forms/Input.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxFieldCss = `
.spx-field{display:flex;flex-direction:column;gap:6px}
.spx-field__label{font-family:var(--font-mono);font-size:10.5px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-field__hint{font-size:12px;color:var(--text-faint)}
.spx-field__hint--error{color:var(--danger);font-family:var(--font-mono);font-size:11px;letter-spacing:0.04em;text-transform:uppercase}
.spx-input{display:flex;align-items:center;gap:8px;height:36px;padding:0 12px;background:var(--surface-card);border:1px solid var(--border-soft);border-radius:var(--radius-0);font-family:var(--font-mono);font-size:13px;color:var(--text-bright);transition:border-color var(--dur-fast)}
.spx-input:hover{border-color:var(--border-default)}
.spx-input:focus-within{border-color:var(--phosphor);outline:2px solid var(--focus-ring);outline-offset:1px}
.spx-input input{all:unset;flex:1;min-width:0}
.spx-input input::placeholder{color:var(--text-faint)}
.spx-input--error{border-color:var(--danger)}
.spx-input__unit{font-size:11px;letter-spacing:0.06em;color:var(--text-faint);text-transform:uppercase}
.spx-input--disabled{opacity:.5;pointer-events:none;background:var(--surface-sunken)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-field-css")) {
  const s = document.createElement("style");
  s.id = "spx-field-css";
  s.textContent = spxFieldCss;
  document.head.appendChild(s);
}
function Input({
  label,
  hint,
  error,
  unit,
  disabled,
  style,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("label", {
    className: `spx-field ${className}`,
    style: style
  }, label && /*#__PURE__*/React.createElement("span", {
    className: "spx-field__label"
  }, label), /*#__PURE__*/React.createElement("span", {
    className: `spx-input ${error ? "spx-input--error" : ""} ${disabled ? "spx-input--disabled" : ""}`
  }, /*#__PURE__*/React.createElement("input", _extends({
    disabled: disabled
  }, rest)), unit && /*#__PURE__*/React.createElement("span", {
    className: "spx-input__unit"
  }, unit)), error ? /*#__PURE__*/React.createElement("span", {
    className: "spx-field__hint spx-field__hint--error"
  }, error) : hint ? /*#__PURE__*/React.createElement("span", {
    className: "spx-field__hint"
  }, hint) : null);
}
Object.assign(__ds_scope, { Input });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/forms/Input.jsx", error: String((e && e.message) || e) }); }

// components/forms/Radio.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxRadioCss = `
.spx-radio{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-radio input{position:absolute;opacity:0;width:0;height:0}
.spx-radio__dot{width:16px;height:16px;flex:none;border:2px solid var(--border-default);border-radius:50%;background:transparent;display:flex;align-items:center;justify-content:center}
.spx-radio__dot::after{content:"";width:8px;height:8px;border-radius:50%;background:var(--phosphor);transform:scale(0);transition:transform var(--dur-fast) var(--ease-draft)}
.spx-radio input:checked+.spx-radio__dot::after{transform:scale(1)}
.spx-radio input:focus-visible+.spx-radio__dot{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-radio--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-radio-css")) {
  const s = document.createElement("style");
  s.id = "spx-radio-css";
  s.textContent = spxRadioCss;
  document.head.appendChild(s);
}
function Radio({
  label,
  disabled,
  style,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("label", {
    className: `spx-radio ${disabled ? "spx-radio--disabled" : ""} ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("input", _extends({
    type: "radio",
    disabled: disabled
  }, rest)), /*#__PURE__*/React.createElement("span", {
    className: "spx-radio__dot"
  }), label && /*#__PURE__*/React.createElement("span", null, label));
}
Object.assign(__ds_scope, { Radio });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/forms/Radio.jsx", error: String((e && e.message) || e) }); }

// components/forms/Select.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
// shares .spx-field label/hint styles
const spxSelectCss = `
.spx-select{position:relative;display:flex;align-items:center;height:36px;background:var(--surface-card);border:1px solid var(--border-soft);transition:border-color var(--dur-fast)}
.spx-select:hover{border-color:var(--border-default)}
.spx-select:focus-within{border-color:var(--phosphor);outline:2px solid var(--focus-ring);outline-offset:1px}
.spx-select select{all:unset;appearance:none;-webkit-appearance:none;flex:1;height:100%;padding:0 30px 0 12px;font-family:var(--font-mono);font-size:13px;color:var(--text-bright);cursor:pointer}
.spx-select option{background:var(--screen);color:var(--text-bright)}
.spx-select svg{position:absolute;right:10px;pointer-events:none}
.spx-select--disabled{opacity:.5;pointer-events:none;background:var(--surface-sunken)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-select-css")) {
  const s = document.createElement("style");
  s.id = "spx-select-css";
  s.textContent = spxSelectCss;
  document.head.appendChild(s);
}
function Select({
  label,
  hint,
  options = [],
  disabled,
  style,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("label", {
    className: `spx-field ${className}`,
    style: style
  }, label && /*#__PURE__*/React.createElement("span", {
    className: "spx-field__label"
  }, label), /*#__PURE__*/React.createElement("span", {
    className: `spx-select ${disabled ? "spx-select--disabled" : ""}`
  }, /*#__PURE__*/React.createElement("select", _extends({
    disabled: disabled
  }, rest), options.map(o => typeof o === "string" ? /*#__PURE__*/React.createElement("option", {
    key: o,
    value: o
  }, o) : /*#__PURE__*/React.createElement("option", {
    key: o.value,
    value: o.value
  }, o.label))), /*#__PURE__*/React.createElement("svg", {
    width: "12",
    height: "12",
    viewBox: "0 0 12 12",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: "1.5"
  }, /*#__PURE__*/React.createElement("path", {
    d: "M2.5 4.5 6 8l3.5-3.5"
  }))), hint && /*#__PURE__*/React.createElement("span", {
    className: "spx-field__hint"
  }, hint));
}
Object.assign(__ds_scope, { Select });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/forms/Select.jsx", error: String((e && e.message) || e) }); }

// components/forms/Switch.jsx
try { (() => {
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
const spxSwitchCss = `
.spx-switch{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-switch input{position:absolute;opacity:0;width:0;height:0}
.spx-switch__track{width:34px;height:18px;flex:none;border:2px solid var(--border-default);background:transparent;position:relative;transition:background var(--dur-fast)}
.spx-switch__track::after{content:"";position:absolute;top:2px;left:2px;width:11px;height:11px;background:var(--lavender);transition:transform var(--dur-fast) var(--ease-draft),background var(--dur-fast)}
.spx-switch input:checked+.spx-switch__track{background:var(--phosphor);border-color:var(--phosphor)}
.spx-switch input:checked+.spx-switch__track::after{transform:translateX(16px);background:var(--screen)}
.spx-switch input:focus-visible+.spx-switch__track{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-switch--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-switch-css")) {
  const s = document.createElement("style");
  s.id = "spx-switch-css";
  s.textContent = spxSwitchCss;
  document.head.appendChild(s);
}
function Switch({
  label,
  disabled,
  style,
  className = "",
  ...rest
}) {
  return /*#__PURE__*/React.createElement("label", {
    className: `spx-switch ${disabled ? "spx-switch--disabled" : ""} ${className}`,
    style: style
  }, /*#__PURE__*/React.createElement("input", _extends({
    type: "checkbox",
    role: "switch",
    disabled: disabled
  }, rest)), /*#__PURE__*/React.createElement("span", {
    className: "spx-switch__track"
  }), label && /*#__PURE__*/React.createElement("span", null, label));
}
Object.assign(__ds_scope, { Switch });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/forms/Switch.jsx", error: String((e && e.message) || e) }); }

// components/iso/DimLabel.jsx
try { (() => {
// Drafting dimension line: |◄—— 1200.0 ——►|
function DimLabel({
  value,
  width = 180,
  vertical = false,
  tone = "ink-1",
  style,
  className = ""
}) {
  const stroke = `var(--${tone})`;
  const L = width,
    mid = L / 2;
  const svg = /*#__PURE__*/React.createElement("svg", {
    width: vertical ? 40 : L,
    height: vertical ? L : 26,
    viewBox: vertical ? `0 0 40 ${L}` : `0 0 ${L} 26`,
    className: className,
    style: style
  }, /*#__PURE__*/React.createElement("g", {
    transform: vertical ? `translate(20 0) rotate(90 0 ${0}) translate(0 -20)` : ""
  }, /*#__PURE__*/React.createElement("line", {
    x1: "0",
    y1: "6",
    x2: "0",
    y2: "20",
    stroke: stroke,
    strokeWidth: "1.5"
  }), /*#__PURE__*/React.createElement("line", {
    x1: L,
    y1: "6",
    x2: L,
    y2: "20",
    stroke: stroke,
    strokeWidth: "1.5"
  }), /*#__PURE__*/React.createElement("line", {
    x1: "0",
    y1: "13",
    x2: L,
    y2: "13",
    stroke: stroke,
    strokeWidth: "1"
  }), /*#__PURE__*/React.createElement("path", {
    d: `M7 10 L1 13 L7 16`,
    fill: "none",
    stroke: stroke,
    strokeWidth: "1"
  }), /*#__PURE__*/React.createElement("path", {
    d: `M${L - 7} 10 L${L - 1} 13 L${L - 7} 16`,
    fill: "none",
    stroke: stroke,
    strokeWidth: "1"
  }), /*#__PURE__*/React.createElement("rect", {
    x: mid - String(value).length * 3.4 - 5,
    y: "5",
    width: String(value).length * 6.8 + 10,
    height: "16",
    fill: "var(--paper-1)"
  }), /*#__PURE__*/React.createElement("text", {
    x: mid,
    y: "17",
    textAnchor: "middle",
    fontFamily: "IBM Plex Mono",
    fontSize: "10.5",
    letterSpacing: "0.5",
    fill: stroke
  }, value)));
  return svg;
}
Object.assign(__ds_scope, { DimLabel });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/iso/DimLabel.jsx", error: String((e && e.message) || e) }); }

// components/iso/IsoUnit.jsx
try { (() => {
// Isometric projection: x → right-down, y → left-down, z → up. k = px per unit.
function isoProject(x, y, z, k) {
  return [(x - y) * 0.866 * k, (x + y) * 0.5 * k - z * k];
}
function IsoUnit({
  w = 3,
  d = 3,
  h = 2,
  k = 24,
  label,
  labelSide = "right",
  hatchTop = false,
  hidden = true,
  nodes = true,
  tone = "ink-1",
  inset = 0.55,
  style,
  className = ""
}) {
  const P = (x, y, z) => isoProject(x, y, z, k);
  const pts = {
    A: P(0, 0, h),
    B: P(w, 0, h),
    C: P(w, d, h),
    D: P(0, d, h),
    E: P(w, 0, 0),
    F: P(w, d, 0),
    G: P(0, d, 0),
    O: P(0, 0, 0)
  };
  const all = Object.values(pts);
  const minX = Math.min(...all.map(p => p[0])),
    maxX = Math.max(...all.map(p => p[0]));
  const minY = Math.min(...all.map(p => p[1])),
    maxY = Math.max(...all.map(p => p[1]));
  const pad = 8,
    W = maxX - minX + pad * 2,
    H = maxY - minY + pad * 2;
  const t = p => `${(p[0] - minX + pad).toFixed(1)},${(p[1] - minY + pad).toFixed(1)}`;
  const stroke = `var(--${tone})`;
  const hatches = [];
  if (hatchTop) for (let i = 1; i <= 3; i++) {
    const m = inset * i / 3;
    hatches.push([P(m, m, h), P(w - m, m, h), P(w - m, d - m, h), P(m, d - m, h)]);
  }
  const labelAnchor = labelSide === "right" ? pts.C : pts.D;
  return /*#__PURE__*/React.createElement("svg", {
    className: className,
    style: style,
    width: W + (label ? 120 : 0),
    height: H,
    viewBox: `0 0 ${W + (label ? 120 : 0)} ${H}`
  }, /*#__PURE__*/React.createElement("polygon", {
    points: [pts.A, pts.B, pts.C, pts.D].map(t).join(" "),
    fill: "var(--paper-0)",
    stroke: stroke,
    strokeWidth: "1.5"
  }), /*#__PURE__*/React.createElement("polygon", {
    points: [pts.B, pts.E, pts.F, pts.C].map(t).join(" "),
    fill: "var(--paper-1)",
    stroke: stroke,
    strokeWidth: "1.5"
  }), /*#__PURE__*/React.createElement("polygon", {
    points: [pts.D, pts.C, pts.F, pts.G].map(t).join(" "),
    fill: "var(--paper-2)",
    stroke: stroke,
    strokeWidth: "1.5"
  }), hidden && /*#__PURE__*/React.createElement("g", {
    stroke: stroke,
    strokeWidth: "1",
    strokeDasharray: "2 3",
    fill: "none"
  }, /*#__PURE__*/React.createElement("polyline", {
    points: [pts.A, pts.O, pts.E].map(t).join(" ")
  }), /*#__PURE__*/React.createElement("polyline", {
    points: [pts.O, pts.G].map(t).join(" ")
  })), hatches.map((q, i) => /*#__PURE__*/React.createElement("polygon", {
    key: i,
    points: q.map(t).join(" "),
    fill: "none",
    stroke: stroke,
    strokeWidth: "1"
  })), nodes && /*#__PURE__*/React.createElement("g", {
    fill: stroke
  }, /*#__PURE__*/React.createElement("circle", {
    cx: t(pts.A).split(",")[0],
    cy: t(pts.A).split(",")[1],
    r: "3.5"
  }), /*#__PURE__*/React.createElement("circle", {
    cx: t(pts.F).split(",")[0],
    cy: t(pts.F).split(",")[1],
    r: "3.5"
  }), /*#__PURE__*/React.createElement("circle", {
    cx: t(pts.B).split(",")[0],
    cy: t(pts.B).split(",")[1],
    r: "6",
    fill: "none",
    stroke: stroke,
    strokeWidth: "1"
  })), label && /*#__PURE__*/React.createElement("g", {
    fontFamily: "IBM Plex Mono",
    fontSize: "10",
    letterSpacing: "1"
  }, /*#__PURE__*/React.createElement("line", {
    x1: t(labelAnchor).split(",")[0],
    y1: t(labelAnchor).split(",")[1],
    x2: parseFloat(t(labelAnchor).split(",")[0]) + 34,
    y2: t(labelAnchor).split(",")[1],
    stroke: "var(--accent)",
    strokeWidth: "1",
    strokeDasharray: "4 3"
  }), /*#__PURE__*/React.createElement("circle", {
    cx: t(labelAnchor).split(",")[0],
    cy: t(labelAnchor).split(",")[1],
    r: "3",
    fill: "var(--accent)"
  }), /*#__PURE__*/React.createElement("text", {
    x: parseFloat(t(labelAnchor).split(",")[0]) + 40,
    y: parseFloat(t(labelAnchor).split(",")[1]) + 3,
    fill: "var(--accent)"
  }, label)));
}
Object.assign(__ds_scope, { isoProject, IsoUnit });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/iso/IsoUnit.jsx", error: String((e && e.message) || e) }); }

// components/iso/IsoRack.jsx
try { (() => {
// Isometric rack: stacked slots on a shared footprint; filled slots hatch their right face.
function IsoRack({
  w = 4,
  d = 3,
  slots = [],
  k = 16,
  label,
  selected,
  onSelectSlot,
  style,
  className = ""
}) {
  const totalH = slots.reduce((a, s) => a + (s.span || 1), 0) || 1;
  const P = (x, y, z) => __ds_scope.isoProject(x, y, z, k);
  const all = [P(0, 0, totalH), P(w, 0, 0), P(0, d, 0), P(w, d, 0), P(w, 0, totalH), P(0, d, totalH)];
  const minX = Math.min(...all.map(p => p[0])),
    maxX = Math.max(...all.map(p => p[0]));
  const minY = Math.min(...all.map(p => p[1])),
    maxY = Math.max(...all.map(p => p[1]));
  const pad = 10,
    padTop = label ? 28 : 10,
    W = maxX - minX + pad * 2,
    H = maxY - minY + pad + padTop;
  const t = p => `${(p[0] - minX + pad).toFixed(1)},${(p[1] - minY + padTop).toFixed(1)}`;
  const tx = p => p[0] - minX + pad,
    ty = p => p[1] - minY + padTop;
  const rightEdgeX = w * 0.866 * k - minX + pad; // rightmost projected point (x=w, y=0)
  let z = 0;
  const slotEls = slots.map((s, i) => {
    const z0 = z,
      z1 = z + (s.span || 1);
    z = z1;
    const A = P(0, 0, z1),
      B = P(w, 0, z1),
      C = P(w, d, z1),
      D = P(0, d, z1),
      E = P(w, 0, z0),
      F = P(w, d, z0),
      G = P(0, d, z0);
    const isSel = selected === i;
    const stroke = isSel ? "var(--accent)" : "var(--ink-1)";
    const faceFill = s.kind && s.kind !== "empty" ? "var(--paper-1)" : "var(--paper-0)";
    // hatch lines on right face (x=w) for filled slots
    const hatch = [];
    if (s.kind && s.kind !== "empty") {
      const n = Math.max(2, Math.round((z1 - z0) * 3));
      for (let j = 1; j < n; j++) {
        const zz = z0 + (z1 - z0) * j / n;
        hatch.push([P(w, 0, zz), P(w, d, zz)]);
      }
    }
    return /*#__PURE__*/React.createElement("g", {
      key: i,
      onClick: onSelectSlot ? () => onSelectSlot(i) : undefined,
      style: onSelectSlot ? {
        cursor: "pointer"
      } : undefined
    }, /*#__PURE__*/React.createElement("polygon", {
      points: [B, E, F, C].map(t).join(" "),
      fill: faceFill,
      stroke: stroke,
      strokeWidth: isSel ? 2.5 : 1.5
    }), /*#__PURE__*/React.createElement("polygon", {
      points: [D, C, F, G].map(t).join(" "),
      fill: "var(--paper-2)",
      stroke: stroke,
      strokeWidth: isSel ? 2.5 : 1.5
    }), hatch.map((l, j) => /*#__PURE__*/React.createElement("line", {
      key: j,
      x1: tx(l[0]),
      y1: ty(l[0]),
      x2: tx(l[1]),
      y2: ty(l[1]),
      stroke: stroke,
      strokeWidth: "1",
      opacity: "0.55"
    })), i === slots.length - 1 && /*#__PURE__*/React.createElement("polygon", {
      points: [A, B, C, D].map(t).join(" "),
      fill: "var(--paper-0)",
      stroke: stroke,
      strokeWidth: "1.5"
    }), s.label && /*#__PURE__*/React.createElement("text", {
      x: rightEdgeX + 8,
      y: (ty(B) + ty(E)) / 2 + 3,
      fontFamily: "IBM Plex Mono",
      fontSize: "9",
      letterSpacing: "0.8",
      fill: isSel ? "var(--accent)" : "var(--ink-2)"
    }, s.label));
  });
  const topA = P(0, 0, totalH),
    base = P(w, d, 0);
  return /*#__PURE__*/React.createElement("svg", {
    className: className,
    style: style,
    width: W + 90,
    height: H,
    viewBox: `0 0 ${W + 90} ${H}`
  }, slotEls, /*#__PURE__*/React.createElement("circle", {
    cx: tx(topA),
    cy: ty(topA),
    r: "3.5",
    fill: "var(--ink-1)"
  }), /*#__PURE__*/React.createElement("circle", {
    cx: tx(base),
    cy: ty(base),
    r: "3.5",
    fill: "var(--ink-1)"
  }), label && /*#__PURE__*/React.createElement("text", {
    x: tx(P(0, 0, totalH)),
    y: ty(P(0, 0, totalH)) - 8,
    fontFamily: "IBM Plex Mono",
    fontSize: "10",
    letterSpacing: "1",
    fill: "var(--ink-1)"
  }, label));
}
Object.assign(__ds_scope, { IsoRack });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/iso/IsoRack.jsx", error: String((e && e.message) || e) }); }

// components/navigation/Tabs.jsx
try { (() => {
const spxTabsCss = `
.spx-tabs{display:flex;gap:2px;border-bottom:2px solid var(--border-default)}
.spx-tab{all:unset;box-sizing:border-box;cursor:pointer;padding:9px 14px 7px;font-family:var(--font-mono);font-size:11.5px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-muted);border-bottom:2.5px solid transparent;margin-bottom:-2px;transition:color var(--dur-fast)}
.spx-tab:hover{color:var(--text-bright)}
.spx-tab:focus-visible{outline:2px solid var(--focus-ring);outline-offset:-2px}
.spx-tab--active{color:var(--phosphor);border-bottom-color:var(--phosphor);border-bottom-width:3px}
.spx-tab__count{color:var(--text-faint);margin-left:6px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tabs-css")) {
  const s = document.createElement("style");
  s.id = "spx-tabs-css";
  s.textContent = spxTabsCss;
  document.head.appendChild(s);
}
function Tabs({
  tabs = [],
  value,
  defaultValue,
  onChange,
  style,
  className = ""
}) {
  const [internal, setInternal] = React.useState(defaultValue ?? (tabs[0] && tabs[0].value));
  const active = value !== undefined ? value : internal;
  const pick = v => {
    if (value === undefined) setInternal(v);
    onChange && onChange(v);
  };
  return /*#__PURE__*/React.createElement("div", {
    className: `spx-tabs ${className}`,
    style: style,
    role: "tablist"
  }, tabs.map(t => /*#__PURE__*/React.createElement("button", {
    key: t.value,
    role: "tab",
    "aria-selected": active === t.value,
    className: `spx-tab ${active === t.value ? "spx-tab--active" : ""}`,
    onClick: () => pick(t.value)
  }, t.label, t.count !== undefined && /*#__PURE__*/React.createElement("span", {
    className: "spx-tab__count"
  }, t.count))));
}
Object.assign(__ds_scope, { Tabs });
})(); } catch (e) { __ds_ns.__errors.push({ path: "components/navigation/Tabs.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/IssueExtras.jsx
try { (() => {
const extrasHead = {
  display: "flex",
  alignItems: "center",
  gap: 10,
  justifyContent: "space-between",
  flexWrap: "wrap"
};
const extrasRow = {
  fontFamily: "var(--font-mono)",
  fontSize: 12.5
};
function isCircling(issue) {
  const L = window.SMFeatures.circleLimit;
  const attempts = (issue.history || []).filter(h => h.result !== "introduced").length;
  return attempts >= L.attempts || (issue.tokens || 0) >= L.tokensK;
}
function SpendLine({
  issue
}) {
  const {
    Meter,
    Badge
  } = DS;
  const L = window.SMFeatures.circleLimit;
  const attempts = (issue.history || []).filter(h => h.result !== "introduced").length;
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement(Meter, {
    label: "Spend on this issue · " + attempts + " attempt" + (attempts === 1 ? "" : "s"),
    value: issue.tokens || 0,
    max: 120,
    limit: L.tokensK,
    unit: "k tokens"
  }), isCircling(issue) && /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "center",
      flexWrap: "wrap",
      border: "2px dashed var(--warn)",
      padding: "8px 12px"
    }
  }, /*#__PURE__*/React.createElement(Badge, {
    tone: "warn",
    dot: true
  }, "Going in circles?"), /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13,
      color: "var(--text-body)"
    }
  }, attempts, " attempts and ", issue.tokens, "k tokens. Try \"Investigate only\" before another fix.")));
}
function CapturedContext({
  issue,
  include,
  setInclude
}) {
  const {
    LogStream,
    Switch,
    Badge
  } = DS;
  const c = issue.console || [],
    n = issue.network || [];
  if (!c.length && !n.length) return /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      color: "var(--text-faint)",
      border: "1px dashed var(--border-soft)",
      padding: "10px 12px"
    }
  }, "No console or network capture with this screenshot");
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: extrasHead
  }, /*#__PURE__*/React.createElement("span", {
    style: kitMono
  }, "Captured with screenshot \xB7 browser extension"), /*#__PURE__*/React.createElement(Switch, {
    label: "Include in packet",
    checked: include,
    onChange: e => setInclude(e.target.checked)
  })), c.length > 0 && /*#__PURE__*/React.createElement(LogStream, {
    inverse: true,
    lines: c
  }), n.length > 0 && /*#__PURE__*/React.createElement("div", {
    style: {
      border: "1px solid var(--border-soft)"
    }
  }, n.map((r, i) => /*#__PURE__*/React.createElement("div", {
    key: i,
    style: {
      ...extrasRow,
      display: "grid",
      gridTemplateColumns: "48px minmax(0,1fr) 52px 56px",
      gap: 12,
      padding: "5px 12px",
      borderTop: i ? "1px solid var(--border-hair)" : 0,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      color: "var(--lavender)"
    }
  }, r.method), /*#__PURE__*/React.createElement("span", {
    style: {
      overflow: "hidden",
      textOverflow: "ellipsis",
      whiteSpace: "nowrap"
    }
  }, r.url), /*#__PURE__*/React.createElement("span", null, r.status >= 400 ? /*#__PURE__*/React.createElement(Badge, {
    tone: "danger"
  }, r.status) : /*#__PURE__*/React.createElement("span", {
    style: {
      color: "var(--ok)"
    }
  }, r.status)), /*#__PURE__*/React.createElement("span", {
    style: {
      color: "var(--text-faint)",
      textAlign: "right"
    }
  }, r.ms, "ms")))));
}
function ReproSteps({
  steps,
  onChange,
  toast
}) {
  const {
    Input,
    Button
  } = DS;
  const [draft, setDraft] = React.useState("");
  const [rec, setRec] = React.useState(false);
  const recRef = React.useRef(null);
  const add = t => {
    const v = (t || draft).trim();
    if (!v) return;
    onChange([...steps, v]);
    setDraft("");
  };
  const toggleRec = () => {
    if (rec) {
      recRef.current && recRef.current.stop();
      setRec(false);
      return;
    }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      toast("Dictation isn't available in this browser", "warn");
      return;
    }
    const r = new SR();
    r.continuous = true;
    r.interimResults = false;
    r.onresult = e => {
      const t = e.results[e.results.length - 1][0].transcript;
      t.split(/\b(?:then|next)\b/i).map(s => s.trim()).filter(Boolean).forEach(s => onChange(prev => [...prev, s.replace(/^./, c => c.toUpperCase())]));
    };
    r.onend = () => setRec(false);
    recRef.current = r;
    r.start();
    setRec(true);
  };
  const move = (i, d) => {
    const n = [...steps];
    const j = i + d;
    if (j < 0 || j >= n.length) return;
    [n[i], n[j]] = [n[j], n[i]];
    onChange(n);
  };
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: extrasHead
  }, /*#__PURE__*/React.createElement("span", {
    style: kitMono
  }, "Repro steps"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: rec ? "danger" : "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: rec ? "Square" : "Mic"
    }),
    onClick: toggleRec
  }, rec ? "Stop dictation" : "Dictate")), steps.length > 0 && /*#__PURE__*/React.createElement("ol", {
    style: {
      margin: 0,
      padding: 0,
      listStyle: "none",
      border: "1px solid var(--border-soft)"
    }
  }, steps.map((s, i) => /*#__PURE__*/React.createElement("li", {
    key: i,
    style: {
      display: "grid",
      gridTemplateColumns: "28px minmax(0,1fr) auto",
      gap: 10,
      alignItems: "center",
      padding: "6px 10px",
      borderTop: i ? "1px solid var(--border-hair)" : 0
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-display)",
      fontSize: 20,
      color: "var(--phosphor)",
      lineHeight: 1
    }
  }, i + 1, "."), /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13.5
    }
  }, s), /*#__PURE__*/React.createElement("span", {
    style: {
      display: "flex",
      gap: 2,
      color: "var(--text-faint)"
    }
  }, /*#__PURE__*/React.createElement("button", {
    "aria-label": "Move up",
    onClick: () => move(i, -1),
    style: {
      all: "unset",
      cursor: "pointer",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "ChevronUp",
    size: 14
  })), /*#__PURE__*/React.createElement("button", {
    "aria-label": "Move down",
    onClick: () => move(i, 1),
    style: {
      all: "unset",
      cursor: "pointer",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "ChevronDown",
    size: 14
  })), /*#__PURE__*/React.createElement("button", {
    "aria-label": "Remove step",
    onClick: () => onChange(steps.filter((_, j) => j !== i)),
    style: {
      all: "unset",
      cursor: "pointer",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "X",
    size: 14
  })))))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "flex-end"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1
    }
  }, /*#__PURE__*/React.createElement(Input, {
    placeholder: rec ? "Listening… say “then” between steps" : "Add a step and press Enter",
    value: draft,
    onChange: e => setDraft(e.target.value),
    onKeyDown: e => e.key === "Enter" && add()
  })), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    onClick: () => add()
  }, "Add")));
}
function IssueHistory({
  issue,
  go
}) {
  const {
    Badge
  } = DS;
  const h = issue.history || [];
  const tone = {
    introduced: "neutral",
    "still broken": "danger",
    fixed: "ok",
    verified: "ok"
  };
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: kitMono
  }, "Session history \xB7 ", h.length), !h.length && /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      color: "var(--text-faint)",
      border: "1px dashed var(--border-soft)",
      padding: "10px 12px"
    }
  }, "No sessions have touched this issue yet"), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column"
    }
  }, h.map((s, i) => /*#__PURE__*/React.createElement("div", {
    key: i,
    style: {
      display: "grid",
      gridTemplateColumns: "18px minmax(0,1fr)",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      width: 10,
      height: 10,
      marginTop: 5,
      background: s.result === "fixed" ? "var(--phosphor)" : s.result === "still broken" ? "var(--danger)" : "var(--lavender)"
    }
  }), i < h.length - 1 && /*#__PURE__*/React.createElement("span", {
    style: {
      flex: 1,
      width: 0,
      borderLeft: "2px dashed var(--border-default)"
    }
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      paddingBottom: 14,
      display: "flex",
      flexDirection: "column",
      gap: 4,
      minWidth: 0
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      alignItems: "center",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("button", {
    onClick: () => go && go("session"),
    style: {
      all: "unset",
      cursor: "pointer",
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      color: "var(--phosphor)",
      textDecoration: "underline",
      textUnderlineOffset: 3
    }
  }, s.session), /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, s.when, " \xB7 ", s.tokens, "k"), /*#__PURE__*/React.createElement(Badge, {
    tone: tone[s.result]
  }, s.result)), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13,
      textWrap: "pretty"
    }
  }, s.summary), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6,
      flexWrap: "wrap"
    }
  }, s.files.map(f => /*#__PURE__*/React.createElement("span", {
    key: f,
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--lavender)",
      border: "1px solid var(--border-soft)",
      padding: "1px 6px"
    }
  }, f))))))));
}
function renderTemplate(tplId, body) {
  const t = window.SMFeatures.templates.find(x => x.id === tplId) || window.SMFeatures.templates[0];
  return [t.intro, "", body, t.outro ? "" : null, t.outro || null].filter(x => x !== null).join("\n");
}
function BatchSendDialog({
  open,
  onClose,
  issues,
  onSend
}) {
  const {
    Dialog,
    Button,
    Checkbox,
    Select,
    Badge
  } = DS;
  const [order, setOrder] = React.useState([]);
  const [picked, setPicked] = React.useState({});
  const [tpl, setTpl] = React.useState("fix");
  React.useEffect(() => {
    if (!open) return;
    const rank = {
      blocker: 0,
      major: 1,
      minor: 2,
      polish: 3
    };
    const o = issues.filter(i => i.status === "open").sort((a, b) => rank[a.severity] - rank[b.severity]).map(i => i.id);
    setOrder(o);
    setPicked(Object.fromEntries(o.map(id => [id, true])));
  }, [open]);
  const move = (k, d) => {
    const n = [...order];
    const j = k + d;
    if (j < 0 || j >= n.length) return;
    [n[k], n[j]] = [n[j], n[k]];
    setOrder(n);
  };
  const chosen = order.filter(id => picked[id]);
  return /*#__PURE__*/React.createElement(Dialog, {
    open: open,
    title: "Send open issues to Claude Code",
    onClose: onClose,
    footer: /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Button, {
      variant: "ghost",
      onClick: onClose
    }, "Cancel"), /*#__PURE__*/React.createElement(Button, {
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Send"
      }),
      disabled: !chosen.length,
      onClick: () => onSend(chosen, tpl)
    }, "Send ", chosen.length, " in this order"))
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 14,
      width: "min(520px, 80vw)"
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Template",
    value: tpl,
    onChange: e => setTpl(e.target.value),
    options: window.SMFeatures.templates.map(t => ({
      value: t.id,
      label: t.name
    }))
  }), /*#__PURE__*/React.createElement("div", {
    style: kitMono
  }, "Order \xB7 sorted by severity, then yours"), !order.length && /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "No open issues"), /*#__PURE__*/React.createElement("div", {
    style: {
      border: "1px solid var(--border-soft)"
    }
  }, order.map((id, k) => {
    const i = issues.find(x => x.id === id);
    return /*#__PURE__*/React.createElement("div", {
      key: id,
      style: {
        display: "grid",
        gridTemplateColumns: "auto 26px minmax(0,1fr) auto auto",
        gap: 10,
        alignItems: "center",
        padding: "8px 10px",
        borderTop: k ? "1px solid var(--border-hair)" : 0,
        opacity: picked[id] ? 1 : 0.5
      }
    }, /*#__PURE__*/React.createElement(Checkbox, {
      checked: !!picked[id],
      onChange: e => setPicked({
        ...picked,
        [id]: e.target.checked
      })
    }), /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-display)",
        fontSize: 20,
        color: "var(--phosphor)",
        lineHeight: 1
      }
    }, picked[id] ? chosen.indexOf(id) + 1 + "." : "–"), /*#__PURE__*/React.createElement("span", {
      style: {
        fontSize: 13.5,
        minWidth: 0
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-faint)",
        marginRight: 8
      }
    }, i.id), i.title || "Untitled issue"), /*#__PURE__*/React.createElement(Badge, {
      tone: sevTone[i.severity]
    }, i.severity), /*#__PURE__*/React.createElement("span", {
      style: {
        display: "flex",
        color: "var(--text-faint)"
      }
    }, /*#__PURE__*/React.createElement("button", {
      "aria-label": "Move up",
      onClick: () => move(k, -1),
      style: {
        all: "unset",
        cursor: "pointer",
        display: "grid"
      }
    }, /*#__PURE__*/React.createElement(Icon, {
      name: "ChevronUp"
    })), /*#__PURE__*/React.createElement("button", {
      "aria-label": "Move down",
      onClick: () => move(k, 1),
      style: {
        all: "unset",
        cursor: "pointer",
        display: "grid"
      }
    }, /*#__PURE__*/React.createElement(Icon, {
      name: "ChevronDown"
    }))));
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13,
      color: "var(--text-muted)"
    }
  }, "Sent as one prompt: \u201CFix these in order. Finish and test each one before starting the next.\u201D")));
}
Object.assign(window, {
  isCircling,
  SpendLine,
  CapturedContext,
  ReproSteps,
  IssueHistory,
  renderTemplate,
  BatchSendDialog
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/IssueExtras.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/MemoryScreen.jsx
try { (() => {
function MemoryScreen({
  toast
}) {
  const {
    Card,
    Badge,
    Button,
    Tag,
    Input,
    Select,
    Checkbox,
    Switch,
    Radio,
    Dialog,
    Tabs
  } = DS;
  const [items, setItems] = React.useState(window.SMData.memory);
  const [q, setQ] = React.useState("");
  const [scope, setScope] = React.useState("All scopes");
  const [filters, setFilters] = React.useState(["convention", "incident"]);
  const [sel, setSel] = React.useState(items[0].id);
  const [open, setOpen] = React.useState(false);
  const [draft, setDraft] = React.useState({
    title: "",
    body: "",
    kind: "convention",
    global: false
  });
  const [rev, setRev] = React.useState(window.SMFeatures.memoryReview);
  const [view, setView] = React.useState("all");
  const [editing, setEditing] = React.useState(null);
  const needs = m => rev[m.id] === false;
  const needCount = items.filter(needs).length;
  const kinds = ["convention", "incident", "preference", "fact"];
  const shown = items.filter(m => (view === "all" || needs(m)) && (scope === "All scopes" || m.scope === scope) && (!filters.length || filters.includes(m.kind)) && (m.title + m.body).toLowerCase().includes(q.toLowerCase()));
  const cur = items.find(m => m.id === sel) || shown[0];
  const save = () => {
    const id = "M-" + (129 + items.length - 5);
    setItems([{
      id,
      scope: draft.global ? "global" : "orbit-api",
      kind: draft.kind,
      title: draft.title || "Untitled note",
      body: draft.body,
      source: "manual",
      updated: "now",
      tags: []
    }, ...items]);
    setSel(id);
    setOpen(false);
    setDraft({
      title: "",
      body: "",
      kind: "convention",
      global: false
    });
    toast(id + " written to memory");
  };
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Memory"],
    actions: /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Plus"
      }),
      onClick: () => setOpen(true)
    }, "New entry")
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "14px 20px",
      display: "flex",
      gap: 14,
      alignItems: "flex-end",
      flexWrap: "wrap",
      borderBottom: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      width: 280
    }
  }, /*#__PURE__*/React.createElement(Input, {
    label: "Search",
    placeholder: "jwt, backpressure\u2026",
    value: q,
    onChange: e => setQ(e.target.value)
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      width: 180
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Scope",
    value: scope,
    onChange: e => setScope(e.target.value),
    options: ["All scopes", "global", "orbit-api", "ground-ui", "telemetry-pipe", "infra"]
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6,
      flexWrap: "wrap",
      paddingBottom: 6
    }
  }, filters.map(f => /*#__PURE__*/React.createElement(Tag, {
    key: f,
    onRemove: () => setFilters(filters.filter(x => x !== f))
  }, f)), kinds.filter(k => !filters.includes(k)).map(k => /*#__PURE__*/React.createElement("button", {
    key: k,
    onClick: () => setFilters([...filters, k]),
    style: {
      all: "unset",
      cursor: "pointer",
      ...kitMono,
      fontSize: 10,
      color: "var(--text-faint)",
      padding: "3px 6px"
    }
  }, "+ ", k)))), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "10px 20px 0"
    }
  }, /*#__PURE__*/React.createElement(Tabs, {
    value: view,
    onChange: setView,
    tabs: [{
      value: "all",
      label: "All entries",
      count: items.length
    }, {
      value: "review",
      label: "Needs review",
      count: needCount
    }]
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1,
      minHeight: 0,
      display: "grid",
      gridTemplateColumns: "minmax(0,1fr) minmax(0,1.1fr)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      overflow: "auto",
      borderRight: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      padding: "12px 20px"
    }
  }, shown.length, " entries"), shown.map(m => /*#__PURE__*/React.createElement("div", {
    key: m.id,
    onClick: () => setSel(m.id),
    style: {
      padding: "12px 20px",
      cursor: "pointer",
      borderLeft: "3px solid " + (cur && cur.id === m.id ? "var(--accent)" : "transparent"),
      background: cur && cur.id === m.id ? "var(--surface-hover)" : "transparent",
      borderTop: "1px solid var(--border-hair)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, m.id), /*#__PURE__*/React.createElement(Badge, null, m.kind), needs(m) && /*#__PURE__*/React.createElement(Badge, {
    tone: "warn",
    dot: true
  }, "Review"), /*#__PURE__*/React.createElement("span", {
    style: {
      marginLeft: "auto",
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, m.scope)), /*#__PURE__*/React.createElement("div", {
    style: {
      fontWeight: 500,
      marginTop: 6
    }
  }, m.title), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13,
      color: "var(--text-muted)",
      marginTop: 2,
      overflow: "hidden",
      textOverflow: "ellipsis",
      whiteSpace: "nowrap"
    }
  }, m.body)))), /*#__PURE__*/React.createElement("div", {
    style: {
      overflow: "auto",
      padding: 24,
      backgroundImage: "var(--bg-dots)",
      backgroundSize: "var(--bg-dots-size)"
    }
  }, cur && /*#__PURE__*/React.createElement(Card, {
    label: cur.id + " · " + cur.kind,
    labelRight: /*#__PURE__*/React.createElement(Badge, {
      tone: cur.tags.includes("open") ? "warn" : "ok",
      dot: true
    }, cur.tags.includes("open") ? "Open" : "Active"),
    titleBlock: {
      left: "SRC " + cur.source + " · " + cur.scope,
      right: "UPDATED " + cur.updated
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 14
    }
  }, /*#__PURE__*/React.createElement("h2", {
    style: {
      margin: 0,
      fontFamily: "var(--font-display)",
      fontSize: "var(--text-xl)",
      lineHeight: "var(--leading-tight)",
      letterSpacing: "var(--tracking-display)"
    }
  }, cur.title), needs(cur) && editing !== cur.id && /*#__PURE__*/React.createElement("div", {
    style: {
      border: "2px dashed var(--warn)",
      padding: "10px 12px",
      display: "flex",
      flexDirection: "column",
      gap: 10
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5
    }
  }, "Claude saved this in ", /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      color: "var(--phosphor)"
    }
  }, cur.source), ". It goes into every new ", cur.scope, " session. Is it right?"), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Check"
    }),
    onClick: () => {
      setRev({
        ...rev,
        [cur.id]: true
      });
      toast(cur.id + " confirmed");
    }
  }, "Correct"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Pencil"
    }),
    onClick: () => setEditing(cur.id)
  }, "Fix it"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "danger",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Trash2"
    }),
    onClick: () => {
      setItems(items.filter(x => x.id !== cur.id));
      toast(cur.id + " deleted · won't be used again", "warn");
    }
  }, "Wrong, delete"))), editing === cur.id ? /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("textarea", {
    defaultValue: cur.body,
    id: "sm-mem-edit",
    style: {
      width: "100%",
      boxSizing: "border-box",
      minHeight: 100,
      resize: "vertical",
      padding: "8px 12px",
      background: "var(--surface-sunken)",
      border: "2px solid var(--border-default)",
      fontFamily: "var(--font-mono)",
      fontSize: 13.5,
      lineHeight: 1.5,
      color: "var(--text-body)",
      outline: "none"
    }
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    onClick: () => {
      const v = document.getElementById("sm-mem-edit").value;
      setItems(items.map(x => x.id === cur.id ? {
        ...x,
        body: v,
        updated: "now"
      } : x));
      setRev({
        ...rev,
        [cur.id]: true
      });
      setEditing(null);
      toast(cur.id + " corrected");
    }
  }, "Save correction"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    onClick: () => setEditing(null)
  }, "Cancel"))) : /*#__PURE__*/React.createElement("p", {
    style: {
      margin: 0,
      textWrap: "pretty"
    }
  }, cur.body), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6
    }
  }, cur.tags.map(t => /*#__PURE__*/React.createElement(Tag, {
    key: t
  }, t))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      borderTop: "1px solid var(--border-hair)",
      paddingTop: 14
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Send"
    }),
    onClick: () => toast("Injected into S-0142 context")
  }, "Inject into session"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Trash2"
    }),
    onClick: () => {
      setItems(items.filter(x => x.id !== cur.id));
      toast(cur.id + " archived", "warn");
    }
  }, "Archive")))))), /*#__PURE__*/React.createElement(Dialog, {
    open: open,
    title: "New memory entry",
    onClose: () => setOpen(false),
    footer: /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Button, {
      variant: "ghost",
      onClick: () => setOpen(false)
    }, "Cancel"), /*#__PURE__*/React.createElement(Button, {
      onClick: save
    }, "Write entry"))
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 14,
      width: 420
    }
  }, /*#__PURE__*/React.createElement(Input, {
    label: "Title",
    placeholder: "JWT exp is in seconds",
    value: draft.title,
    onChange: e => setDraft({
      ...draft,
      title: e.target.value
    })
  }), /*#__PURE__*/React.createElement(Input, {
    label: "Note",
    placeholder: "What should the agent remember?",
    value: draft.body,
    onChange: e => setDraft({
      ...draft,
      body: e.target.value
    })
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 16
    }
  }, kinds.map(k => /*#__PURE__*/React.createElement(Radio, {
    key: k,
    name: "kind",
    label: k,
    checked: draft.kind === k,
    onChange: () => setDraft({
      ...draft,
      kind: k
    })
  }))), /*#__PURE__*/React.createElement(Switch, {
    label: "Global \u2014 share across all projects",
    checked: draft.global,
    onChange: e => setDraft({
      ...draft,
      global: e.target.checked
    })
  }), /*#__PURE__*/React.createElement(Checkbox, {
    label: "Pin to every new session",
    defaultChecked: true
  }))));
}
window.MemoryScreen = MemoryScreen;
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/MemoryScreen.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/OverviewScreen.jsx
try { (() => {
function OverviewScreen({
  go
}) {
  const {
    Card,
    Badge,
    Button,
    StatReadout,
    Meter
  } = DS;
  const d = window.SMData;
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Overview"],
    actions: /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Plus"
      }),
      onClick: () => go("session")
    }, "New session")
  }), /*#__PURE__*/React.createElement("main", {
    style: {
      flex: 1,
      overflow: "auto",
      padding: 24,
      backgroundImage: "var(--bg-grid-fine)",
      display: "flex",
      flexDirection: "column",
      gap: 24
    }
  }, /*#__PURE__*/React.createElement(Card, {
    label: "Today",
    labelRight: /*#__PURE__*/React.createElement("span", null, "2026-10-16")
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(4,minmax(0,1fr))",
      gap: 16
    }
  }, /*#__PURE__*/React.createElement(StatReadout, {
    label: "Active sessions",
    value: "1",
    delta: "\u25B2 1 since 13:00",
    deltaTone: "accent"
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Memory entries",
    value: "128",
    delta: "\u25B2 6 today"
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Tokens used",
    value: "200.2",
    unit: "k",
    delta: "40% of daily budget",
    deltaTone: "warn"
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Open errors",
    value: "1",
    delta: "telemetry-pipe",
    deltaTone: "danger"
  }))), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      marginBottom: 10
    }
  }, "Projects \xB7 ", d.projects.length), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))",
      gap: 20
    }
  }, d.projects.map(p => /*#__PURE__*/React.createElement(Card, {
    key: p.id,
    label: p.name,
    labelRight: /*#__PURE__*/React.createElement(Badge, {
      tone: statusTone[p.status],
      dot: true
    }, statusLabel[p.status]),
    titleBlock: {
      left: p.path,
      right: p.updated
    },
    style: {
      cursor: "pointer"
    },
    onClick: () => go("memory")
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 10
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement(Picto, {
    kind: p.sessions ? "laptop" : "desktop",
    highlight: p.status === "warn"
  }), /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 12.5,
      display: "flex",
      gap: 6,
      alignItems: "center",
      color: "var(--text-bright)"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "GitBranch",
    size: 14
  }), p.branch)), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 20
    }
  }, /*#__PURE__*/React.createElement(StatReadout, {
    label: "Sessions",
    value: p.sessions
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Memory",
    value: p.memory
  }))))))), /*#__PURE__*/React.createElement(Card, {
    label: "Recent sessions",
    labelRight: /*#__PURE__*/React.createElement("a", {
      href: "#",
      onClick: e => {
        e.preventDefault();
        go("session");
      },
      style: {
        color: "inherit"
      }
    }, "View all \u2192"),
    padded: false
  }, d.sessions.map((s, i) => /*#__PURE__*/React.createElement("div", {
    key: s.id,
    onClick: () => go("session"),
    style: {
      display: "grid",
      gridTemplateColumns: "80px minmax(0,1fr) 140px 80px 90px",
      gap: 16,
      alignItems: "center",
      padding: "10px 14px",
      borderTop: i ? "1px solid var(--border-hair)" : 0,
      cursor: "pointer"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      color: "var(--text-faint)"
    }
  }, s.id), /*#__PURE__*/React.createElement("span", {
    style: {
      fontWeight: 500
    }
  }, s.title), /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      color: "var(--text-muted)"
    }
  }, s.project), /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      color: "var(--text-muted)"
    }
  }, s.tokens), /*#__PURE__*/React.createElement(Badge, {
    tone: statusTone[s.status],
    dot: true
  }, statusLabel[s.status])))), /*#__PURE__*/React.createElement(Card, {
    quiet: true,
    label: "Context budget"
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(2,minmax(0,1fr))",
      gap: 24
    }
  }, /*#__PURE__*/React.createElement(Meter, {
    label: "Daily tokens",
    value: 200,
    max: 500,
    unit: "k",
    limit: 400
  }), /*#__PURE__*/React.createElement(Meter, {
    label: "Memory index",
    value: 128,
    max: 160,
    limit: 150,
    unit: "entries"
  })))));
}
window.OverviewScreen = OverviewScreen;
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/OverviewScreen.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/ReviewChecklist.jsx
try { (() => {
const clCodeStyle = {
  fontFamily: "var(--font-mono)",
  fontSize: "0.9em",
  background: "var(--paper-2)",
  border: "1px solid var(--border-hair)",
  padding: "0 4px"
};
function clInline(s) {
  const out = [];
  String(s || "").split(/(`[^`]*`)/).forEach((p, i) => {
    if (p.length > 1 && p[0] === "`" && p[p.length - 1] === "`") return out.push(/*#__PURE__*/React.createElement("code", {
      key: i,
      style: clCodeStyle
    }, p.slice(1, -1)));
    p.split(/(\*\*[^*]+\*\*)/).forEach((q, j) => {
      if (q.length > 4 && q.startsWith("**") && q.endsWith("**")) out.push(/*#__PURE__*/React.createElement("strong", {
        key: i + "-" + j,
        style: {
          fontWeight: 600,
          color: "var(--text-body)"
        }
      }, q.slice(2, -2)));else if (q) out.push(/*#__PURE__*/React.createElement(React.Fragment, {
        key: i + "-" + j
      }, q));
    });
  });
  return out;
}
function clBlocks(lines) {
  const out = [];
  let para = null,
    k = 0;
  const flush = () => {
    if (para) {
      out.push(para);
      para = null;
    }
  };
  while (k < lines.length) {
    const t = lines[k].trim();
    if (!t) {
      flush();
      k++;
      continue;
    }
    if (t.startsWith("```")) {
      flush();
      const code = [];
      k++;
      while (k < lines.length && !lines[k].trim().startsWith("```")) code.push(lines[k++]);
      k++;
      const ind = Math.min(...code.filter(c => c.trim()).map(c => c.match(/^ */)[0].length));
      out.push({
        type: "code",
        text: code.map(c => c.slice(isFinite(ind) ? ind : 0)).join("\n")
      });
      continue;
    }
    if (t.startsWith(">")) {
      const q = t.replace(/^>\s?/, "");
      if (para && para.type === "quote") para.text += " " + q;else {
        flush();
        para = {
          type: "quote",
          text: q
        };
      }
      k++;
      continue;
    }
    if (t.startsWith("|")) {
      flush();
      const rows = [];
      while (k < lines.length && lines[k].trim().startsWith("|")) {
        const r = lines[k].trim();
        if (!/^\|[\s|:-]+\|$/.test(r)) rows.push(r.slice(1, -1).split("|").map(c => c.trim()));
        k++;
      }
      out.push({
        type: "table",
        rows
      });
      continue;
    }
    if (/^- /.test(t)) {
      flush();
      para = {
        type: "li",
        text: t.slice(2)
      };
      k++;
      continue;
    }
    const pf = t.match(/^(Pass|Fail):\s*(.*)$/);
    if (pf) {
      flush();
      para = {
        type: pf[1].toLowerCase(),
        text: pf[2]
      };
      k++;
      continue;
    }
    if (para && para.type !== "quote") para.text += " " + t;else {
      flush();
      para = {
        type: "p",
        text: t
      };
    }
    k++;
  }
  flush();
  return out;
}
function parseChecklist(raw) {
  const L = raw.replace(/\r/g, "").split("\n");
  const doc = {
    title: "",
    intro: [],
    meta: [],
    sections: [],
    items: []
  };
  let buf = [],
    sec = null,
    i = 0;
  const flushBuf = () => {
    const b = clBlocks(buf);
    buf = [];
    if (!b.length) return;
    if (sec) sec.content.push({
      kind: "blocks",
      blocks: b
    });else doc.intro.push(...b);
  };
  while (i < L.length) {
    const l = L[i];
    if (/^# /.test(l)) {
      doc.title = l.slice(2).trim();
      i++;
      continue;
    }
    if (/^## /.test(l)) {
      flushBuf();
      sec = {
        title: l.slice(3).trim(),
        content: []
      };
      doc.sections.push(sec);
      i++;
      continue;
    }
    if (/^---\s*$/.test(l)) {
      flushBuf();
      i++;
      continue;
    }
    const m = !sec && l.match(/^\*\*([^*]+?):\*\*\s*(.*)$/);
    if (m) {
      flushBuf();
      let v = m[2];
      i++;
      while (i < L.length && L[i].trim() && !/^(\*\*|#|- |\|)/.test(L[i].trim())) v += " " + L[i++].trim();
      doc.meta.push({
        key: m[1],
        value: v
      });
      continue;
    }
    const it = l.match(/^- \[( |x|X)\]\s*(.*)$/);
    if (it) {
      flushBuf();
      const start = i;
      let id = "",
        title = "",
        rest = it[2];
      const hm = rest.match(/^\*\*([A-Z]+\d+)\.\s*(.*?)\*\*\s*(.*)$/);
      if (hm) {
        id = hm[1];
        title = hm[2].replace(/:$/, "");
        rest = hm[3];
      }
      const body = rest ? [rest] : [];
      i++;
      while (i < L.length) {
        if (!L[i].trim()) {
          let j = i;
          while (j < L.length && !L[j].trim()) j++;
          if (j < L.length && /^\s/.test(L[j])) {
            body.push("");
            i++;
            continue;
          }
          break;
        }
        if (/^\s/.test(L[i])) {
          body.push(L[i].replace(/^ {0,6}/, ""));
          i++;
          continue;
        }
        break;
      }
      let end = i - 1;
      while (end > start && !L[end].trim()) end--;
      const blocks = clBlocks(body);
      if (!title && blocks[0] && blocks[0].type === "p") title = blocks.shift().text;
      const item = {
        id: id || "#" + (doc.items.length + 1),
        title,
        blocks,
        line: start,
        end
      };
      doc.items.push(item);
      if (!sec) {
        sec = {
          title: "",
          content: []
        };
        doc.sections.push(sec);
      }
      sec.content.push({
        kind: "item",
        item
      });
      continue;
    }
    buf.push(l);
    i++;
  }
  flushBuf();
  return doc;
}
function exportReviewed(raw, doc, marks) {
  const L = raw.replace(/\r/g, "").split("\n"),
    out = [],
    byStart = {},
    byEnd = {};
  doc.items.forEach(it => {
    byStart[it.line] = it;
    byEnd[it.end] = it;
  });
  L.forEach((l, idx) => {
    const s = byStart[idx];
    out.push(s ? l.replace(/^- \[( |x|X)\]/, marks[s.id] && marks[s.id].state === "pass" ? "- [x]" : "- [ ]") : l);
    const e = byEnd[idx],
      m = e && marks[e.id];
    if (m && m.state === "fail") {
      out.push("", "      **Seen:**", "      ```");
      (m.seen || "(nothing pasted)").split("\n").forEach(x => out.push("      " + x));
      out.push("      ```");
    }
  });
  return out.join("\n");
}
function ClBlock({
  b,
  toast
}) {
  if (b.type === "p") return /*#__PURE__*/React.createElement("p", {
    style: {
      margin: 0,
      fontSize: 13.5,
      color: "var(--text-muted)",
      textWrap: "pretty"
    }
  }, clInline(b.text));
  if (b.type === "li") return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      fontSize: 13.5,
      color: "var(--text-muted)"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      color: "var(--text-faint)"
    }
  }, "\u2013"), /*#__PURE__*/React.createElement("span", {
    style: {
      textWrap: "pretty"
    }
  }, clInline(b.text)));
  if (b.type === "quote") return /*#__PURE__*/React.createElement("div", {
    style: {
      border: "1px dashed var(--border-soft)",
      background: "var(--surface-sunken)",
      padding: "10px 12px",
      fontSize: 13,
      color: "var(--text-muted)",
      textWrap: "pretty"
    }
  }, clInline(b.text));
  if (b.type === "pass" || b.type === "fail") return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "44px minmax(0,1fr)",
      gap: 10,
      fontSize: 13,
      alignItems: "baseline"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 10,
      fontWeight: 600,
      letterSpacing: "var(--tracking-label)",
      color: b.type === "pass" ? "var(--ok)" : "var(--danger)"
    }
  }, b.type.toUpperCase()), /*#__PURE__*/React.createElement("span", {
    style: {
      textWrap: "pretty"
    }
  }, clInline(b.text)));
  if (b.type === "code") return /*#__PURE__*/React.createElement("div", {
    style: {
      position: "relative",
      background: "var(--inverse-surface)"
    }
  }, /*#__PURE__*/React.createElement("pre", {
    style: {
      margin: 0,
      padding: "10px 44px 10px 14px",
      color: "var(--inverse-text)",
      fontFamily: "var(--font-mono)",
      fontSize: 12.5,
      lineHeight: 1.6,
      whiteSpace: "pre-wrap",
      wordBreak: "break-all"
    }
  }, b.text), /*#__PURE__*/React.createElement("button", {
    "aria-label": "Copy command",
    onClick: () => {
      navigator.clipboard && navigator.clipboard.writeText(b.text);
      toast("Command copied", "info");
    },
    style: {
      all: "unset",
      cursor: "pointer",
      position: "absolute",
      top: 8,
      right: 10,
      color: "var(--inverse-muted)",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "Copy"
  })));
  if (b.type === "table") return /*#__PURE__*/React.createElement("div", {
    style: {
      overflowX: "auto"
    }
  }, /*#__PURE__*/React.createElement("table", {
    style: {
      borderCollapse: "collapse",
      width: "100%",
      fontSize: 13
    }
  }, /*#__PURE__*/React.createElement("tbody", null, b.rows.map((r, i) => /*#__PURE__*/React.createElement("tr", {
    key: i
  }, r.map((c, j) => i === 0 ? /*#__PURE__*/React.createElement("th", {
    key: j,
    style: {
      textAlign: "left",
      padding: "6px 10px",
      borderBottom: "2px solid var(--border-default)",
      fontFamily: "var(--font-mono)",
      fontSize: 10,
      fontWeight: 500,
      letterSpacing: "var(--tracking-label)",
      textTransform: "uppercase",
      color: "var(--text-muted)"
    }
  }, c) : /*#__PURE__*/React.createElement("td", {
    key: j,
    style: {
      padding: "6px 10px",
      borderBottom: "1px solid var(--border-hair)",
      verticalAlign: "top"
    }
  }, clInline(c))))))));
  return null;
}
function ClItem({
  item,
  mark,
  setMark,
  issues,
  onLogIssue,
  onOpenIssue,
  toast
}) {
  const {
    Button,
    Badge
  } = DS;
  const st = mark && mark.state;
  const linked = mark && mark.issue && issues.find(i => i.id === mark.issue);
  const idBg = st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "var(--ink-1)";
  const opts = [{
    v: "pass",
    label: "Pass",
    bg: "var(--ok)"
  }, {
    v: "fail",
    label: "Fail",
    bg: "var(--danger)"
  }];
  return /*#__PURE__*/React.createElement("div", {
    id: "cl-" + item.id,
    style: {
      background: "var(--surface-card)",
      border: "2px solid var(--border-default)",
      boxShadow: st ? "none" : "var(--shadow-plate-sm)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 12,
      alignItems: "flex-start",
      padding: "12px 14px"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      flex: "none",
      minWidth: 30,
      height: 22,
      padding: "0 5px",
      boxSizing: "border-box",
      display: "grid",
      placeItems: "center",
      background: idBg,
      color: "var(--screen)",
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      fontWeight: 600
    }
  }, item.id), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1,
      minWidth: 0,
      fontWeight: 600,
      fontSize: 14.5,
      lineHeight: 1.4,
      paddingTop: 1,
      textWrap: "pretty"
    }
  }, clInline(item.title)), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      border: "1px solid var(--border-soft)",
      flex: "none"
    }
  }, opts.map((o, k) => {
    const on = st === o.v;
    return /*#__PURE__*/React.createElement("button", {
      key: o.v,
      onClick: () => setMark(item.id, {
        state: on ? null : o.v
      }),
      style: {
        all: "unset",
        cursor: "pointer",
        padding: "4px 10px",
        fontFamily: "var(--font-mono)",
        fontSize: 10.5,
        fontWeight: 500,
        letterSpacing: "var(--tracking-label)",
        textTransform: "uppercase",
        background: on ? o.bg : "var(--surface-card)",
        color: on ? "var(--screen)" : "var(--text-muted)",
        borderLeft: k ? "1px solid var(--border-soft)" : 0
      }
    }, o.label);
  }))), item.blocks.length > 0 && /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "0 14px 14px 56px",
      display: "flex",
      flexDirection: "column",
      gap: 10
    }
  }, item.blocks.map((b, i) => /*#__PURE__*/React.createElement(ClBlock, {
    key: i,
    b: b,
    toast: toast
  }))), st === "fail" && /*#__PURE__*/React.createElement("div", {
    style: {
      borderTop: "1px solid var(--border-soft)",
      padding: "12px 14px 14px 56px",
      display: "flex",
      flexDirection: "column",
      gap: 8,
      background: "var(--danger-soft)"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      ...kitMono,
      color: "var(--danger)"
    }
  }, "What you saw"), /*#__PURE__*/React.createElement("textarea", {
    value: mark && mark.seen || "",
    onChange: e => setMark(item.id, {
      seen: e.target.value
    }),
    placeholder: "Paste the output or describe it",
    style: {
      width: "100%",
      boxSizing: "border-box",
      minHeight: 64,
      resize: "vertical",
      padding: "8px 12px",
      background: "var(--surface-card)",
      border: "1px solid var(--danger)",
      fontFamily: "var(--font-mono)",
      fontSize: 12.5,
      lineHeight: 1.5,
      color: "var(--text-body)",
      outline: "none"
    }
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "center"
    }
  }, linked ? /*#__PURE__*/React.createElement("button", {
    onClick: () => onOpenIssue(linked.id),
    style: {
      all: "unset",
      cursor: "pointer"
    }
  }, /*#__PURE__*/React.createElement(Badge, {
    tone: issueTone[linked.status],
    dot: true
  }, linked.id, " \xB7 ", linked.status)) : /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Plus"
    }),
    onClick: () => onLogIssue(item)
  }, "Log issue with screenshot"))));
}
function ReviewChecklist({
  cl,
  marks,
  setMark,
  loadCl,
  issues,
  newIssue,
  setSel,
  pickTab,
  w,
  toast
}) {
  const {
    Card,
    Badge,
    Button,
    Meter
  } = DS;
  const [preview, setPreview] = React.useState(false);
  const fileRef = React.useRef(null);
  if (!cl) return /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 20,
      ...kitMono
    }
  }, "Loading checklist\u2026");
  const {
    doc,
    name,
    raw
  } = cl;
  const total = doc.items.length;
  const marked = doc.items.filter(i => marks[i.id] && marks[i.id].state).length;
  const failed = doc.items.filter(i => marks[i.id] && marks[i.id].state === "fail").length;
  const reviewedName = name.replace(/(_reviewed)?\.md$/i, "_reviewed.md");
  const ticket = ((doc.intro.map(b => b.text).join(" ") + doc.title).match(/[A-Z]+-[A-Z]\d+-\d+/) || [""])[0];
  const fm = name.match(/^(\d+)-(\d{4}-\d{2}-\d{2})_/);
  const mid = w >= 1200;
  const exported = exportReviewed(raw, doc, marks);
  const download = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([exported], {
      type: "text/markdown"
    }));
    a.download = reviewedName;
    a.click();
  };
  const openFile = e => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    f.text().then(t => {
      loadCl(f.name, t);
      toast(f.name + " opened", "info");
    });
    e.target.value = "";
  };
  const jump = id => {
    const el = document.getElementById("cl-" + id);
    const main = el && el.closest("main");
    if (main) main.scrollTo({
      top: main.scrollTop + el.getBoundingClientRect().top - main.getBoundingClientRect().top - 72,
      behavior: "smooth"
    });
  };
  const logIssue = item => {
    const m = marks[item.id] || {};
    const pass = item.blocks.find(b => b.type === "pass");
    const id = newIssue({
      title: item.id + " failed: " + item.title.replace(/\*\*|`/g, ""),
      expected: pass ? pass.text.replace(/`/g, "") : "",
      actual: m.seen || "",
      area: "Other"
    });
    setMark(item.id, {
      issue: id
    });
  };
  const openIssue = id => {
    setSel(id);
    pickTab("issues");
  };
  const sections = doc.sections.filter(s => s.content.some(c => c.kind === "item"));
  return /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("div", {
    style: {
      position: "sticky",
      top: 0,
      zIndex: 5,
      background: "var(--surface-page)",
      borderBottom: "1px solid var(--border-soft)",
      padding: "10px 20px",
      display: "flex",
      gap: 14,
      alignItems: "center",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 220px",
      minWidth: 0
    }
  }, /*#__PURE__*/React.createElement(Meter, {
    label: marked + " of " + total + " marked" + (failed ? " · " + failed + " failed" : ""),
    value: marked,
    max: total
  })), /*#__PURE__*/React.createElement("input", {
    ref: fileRef,
    type: "file",
    accept: ".md,text/markdown",
    onChange: openFile,
    style: {
      display: "none"
    }
  }), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "FolderOpen"
    }),
    onClick: () => fileRef.current.click()
  }, "Open .md"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: preview ? "EyeOff" : "Eye"
    }),
    onClick: () => setPreview(!preview)
  }, preview ? "Hide" : "Preview", " reviewed.md"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Download"
    }),
    onClick: download
  }, "Download"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Send"
    }),
    onClick: () => toast(reviewedName + " sent to Claude Code" + (ticket ? " · " + ticket : ""))
  }, "Send back")), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: mid ? "220px minmax(0,1fr)" : "minmax(0,1fr)",
      gap: 24,
      padding: 20,
      alignItems: "start"
    }
  }, mid && /*#__PURE__*/React.createElement("nav", {
    style: {
      position: "sticky",
      top: 76,
      display: "flex",
      flexDirection: "column",
      gap: 2
    }
  }, sections.map((s, si) => /*#__PURE__*/React.createElement("div", {
    key: si,
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 2,
      marginBottom: 10
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      fontSize: 10,
      color: "var(--text-faint)",
      padding: "0 0 4px"
    }
  }, s.title), s.content.filter(c => c.kind === "item").map(({
    item
  }) => {
    const st = marks[item.id] && marks[item.id].state;
    return /*#__PURE__*/React.createElement("button", {
      key: item.id,
      onClick: () => jump(item.id),
      style: {
        all: "unset",
        cursor: "pointer",
        display: "flex",
        gap: 8,
        alignItems: "center",
        padding: "4px 0",
        fontSize: 12.5,
        color: "var(--text-muted)"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        width: 8,
        height: 8,
        borderRadius: "50%",
        flex: "none",
        background: st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "transparent",
        boxShadow: "0 0 0 1.5px " + (st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "var(--ink-3)")
      }
    }), /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-body)",
        flex: "none"
      }
    }, item.id), /*#__PURE__*/React.createElement("span", {
      style: {
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap"
      }
    }, item.title.replace(/\*\*|`/g, "")));
  })))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 22,
      maxWidth: 820,
      minWidth: 0
    }
  }, preview && /*#__PURE__*/React.createElement("pre", {
    style: {
      margin: 0,
      padding: 14,
      background: "var(--inverse-surface)",
      color: "var(--inverse-text)",
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      lineHeight: 1.6,
      whiteSpace: "pre-wrap",
      wordBreak: "break-word",
      maxHeight: 360,
      overflow: "auto"
    }
  }, exported), /*#__PURE__*/React.createElement(Card, {
    label: name,
    labelRight: fm ? /*#__PURE__*/React.createElement(Badge, {
      tone: "ink"
    }, "Round ", fm[1]) : null,
    titleBlock: {
      left: ticket || "—",
      right: (fm ? fm[2] + " · " : "") + marked + "/" + total + " MARKED"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement("h1", {
    style: {
      margin: 0,
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-lg)",
      fontWeight: 400,
      lineHeight: 1,
      letterSpacing: 0,
      textTransform: "uppercase",
      color: "var(--phosphor)"
    }
  }, doc.title), doc.intro.map((b, i) => /*#__PURE__*/React.createElement(ClBlock, {
    key: i,
    b: b,
    toast: toast
  })), doc.meta.length > 0 && /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "140px minmax(0,1fr)",
      borderTop: "1px solid var(--border-soft)"
    }
  }, doc.meta.map(m => /*#__PURE__*/React.createElement(React.Fragment, {
    key: m.key
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      ...kitMono,
      fontSize: 10,
      padding: "8px 0",
      borderBottom: "1px solid var(--border-hair)"
    }
  }, m.key), /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13,
      padding: "6px 0",
      borderBottom: "1px solid var(--border-hair)",
      textWrap: "pretty"
    }
  }, clInline(m.value))))))), doc.sections.map((s, si) => /*#__PURE__*/React.createElement("section", {
    key: si,
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 12
    }
  }, s.title && /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      color: "var(--text-body)",
      fontSize: 11.5,
      paddingBottom: 6,
      borderBottom: "2px solid var(--border-default)"
    }
  }, s.title), s.content.map((c, ci) => c.kind === "item" ? /*#__PURE__*/React.createElement(ClItem, {
    key: c.item.id,
    item: c.item,
    mark: marks[c.item.id],
    setMark: setMark,
    issues: issues,
    onLogIssue: logIssue,
    onOpenIssue: openIssue,
    toast: toast
  }) : /*#__PURE__*/React.createElement("div", {
    key: ci,
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 10,
      maxWidth: "70ch"
    }
  }, c.blocks.map((b, bi) => /*#__PURE__*/React.createElement(ClBlock, {
    key: bi,
    b: b,
    toast: toast
  })))))))));
}
Object.assign(window, {
  ReviewChecklist,
  parseChecklist,
  exportReviewed
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/ReviewChecklist.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/ReviewIssues.jsx
try { (() => {
const reviewFieldStyle = {
  width: "100%",
  boxSizing: "border-box",
  minHeight: 64,
  resize: "vertical",
  padding: "8px 12px",
  background: "var(--surface-card)",
  border: "1px solid var(--border-soft)",
  fontFamily: "var(--font-body)",
  fontSize: 13.5,
  lineHeight: 1.5,
  color: "var(--text-body)",
  outline: "none"
};
function ReviewArea({
  label,
  value,
  onChange,
  placeholder
}) {
  return /*#__PURE__*/React.createElement("label", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 6
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: kitMono
  }, label), /*#__PURE__*/React.createElement("textarea", {
    style: reviewFieldStyle,
    value: value,
    placeholder: placeholder,
    onChange: e => onChange(e.target.value),
    onFocus: e => e.target.style.borderColor = "var(--border-default)",
    onBlur: e => e.target.style.borderColor = "var(--border-soft)"
  }));
}
function buildPacket(cur, cap, docs, review, withConsole) {
  const out = [`## ${cur.id} · ${cur.title || "Untitled issue"}`, `Review ${review.id} · ${review.project} @ ${review.branch} (${review.commit})`, `Severity: ${cur.severity} · Area: ${cur.area}`, "", "Expected", cur.expected || "—", "", "Actual", cur.actual || "—"];
  if (cap) {
    out.push("", "Screenshot: " + cap.name);
    cur.pins.forEach((p, i) => out.push(`  [${i + 1}] at ${Math.round(p.x)}%, ${Math.round(p.y)}% — ${p.note || "—"}`));
  }
  if ((cur.repro || []).length) {
    out.push("", "Repro steps");
    cur.repro.forEach((s, i) => out.push(`  ${i + 1}. ${s}`));
  }
  if (withConsole && (cur.console || []).length) {
    out.push("", "Console");
    cur.console.forEach(l => out.push(`  ${l.time} ${l.kind}: ${l.text}`));
  }
  if (withConsole && (cur.network || []).filter(n => n.status >= 400).length) {
    out.push("", "Failed requests");
    cur.network.filter(n => n.status >= 400).forEach(n => out.push(`  ${n.method} ${n.url} → ${n.status}`));
  }
  if ((cur.history || []).filter(h => h.result === "still broken").length) {
    out.push("", "Earlier attempts that did not fix it");
    cur.history.filter(h => h.result === "still broken").forEach(h => out.push(`  ${h.session}: ${h.summary}`));
  }
  if (cur.docs.length) {
    out.push("", "Context");
    cur.docs.forEach(id => {
      const d = docs.find(x => x.id === id);
      d && out.push("  " + d.path);
    });
  }
  return out.join("\n");
}
function ReviewIssues({
  issues,
  setIssues,
  captures,
  setCaptures,
  sel,
  setSel,
  newIssue,
  w,
  toast,
  docs,
  review,
  go
}) {
  const {
    Card,
    Badge,
    Button,
    Input,
    Select,
    Tag
  } = DS;
  const [activePin, setActivePin] = React.useState(null);
  const [pinMode, setPinMode] = React.useState(false);
  const [tpl, setTpl] = React.useState("fix");
  const [withConsole, setWithConsole] = React.useState(true);
  const cur = issues.find(i => i.id === sel) || issues[0];
  if (!cur) return null;
  const cap = captures.find(c => c.id === cur.capture);
  const update = patch => setIssues(l => l.map(i => i.id === cur.id ? {
    ...i,
    ...patch
  } : i));
  const mid = w >= 1100,
    wide = w >= 1480;
  const packet = window.renderTemplate(tpl, buildPacket(cur, cap, docs, review, withConsole));
  const setRepro = v => setIssues(l => l.map(i => i.id === cur.id ? {
    ...i,
    repro: typeof v === "function" ? v(i.repro || []) : v
  } : i));
  const attach = cid => {
    update({
      capture: cid || null,
      pins: []
    });
    if (cid) setCaptures(cs => cs.map(c => c.id === cid ? {
      ...c,
      issue: cur.id
    } : c));
  };
  const send = () => {
    update({
      status: "sent",
      sent: "S-0143"
    });
    toast(cur.id + " sent to Claude Code · S-0143");
  };
  const copy = () => {
    navigator.clipboard && navigator.clipboard.writeText(packet);
    toast("Packet copied", "info");
  };
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: mid ? "260px minmax(0,1fr)" : "minmax(0,1fr)",
      minHeight: "100%"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      borderRight: mid ? "1px solid var(--border-soft)" : 0,
      borderBottom: mid ? 0 : "1px solid var(--border-soft)",
      maxHeight: mid ? "none" : 220,
      overflow: "auto"
    }
  }, issues.map(i => /*#__PURE__*/React.createElement("div", {
    key: i.id,
    onClick: () => {
      setSel(i.id);
      setActivePin(null);
      setPinMode(false);
    },
    style: {
      padding: "11px 16px",
      cursor: "pointer",
      borderLeft: "3px solid " + (i.id === cur.id ? "var(--accent)" : "transparent"),
      background: i.id === cur.id ? "var(--surface-hover)" : "transparent",
      borderBottom: "1px solid var(--border-hair)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, i.id), /*#__PURE__*/React.createElement(Badge, {
    tone: sevTone[i.severity]
  }, i.severity), /*#__PURE__*/React.createElement("span", {
    style: {
      marginLeft: "auto"
    }
  }, /*#__PURE__*/React.createElement(Badge, {
    tone: issueTone[i.status],
    dot: true
  }, i.status))), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      fontWeight: 500,
      marginTop: 6,
      color: i.status === "fixed" || i.status === "verified" ? "var(--text-faint)" : "var(--text-body)"
    }
  }, i.title || "Untitled issue"), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      marginTop: 4,
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: isCircling(i) ? "var(--warn)" : "var(--text-faint)"
    }
  }, /*#__PURE__*/React.createElement("span", null, i.tokens || 0, "k tokens"), /*#__PURE__*/React.createElement("span", null, (i.history || []).length, " sessions"), isCircling(i) && /*#__PURE__*/React.createElement("span", null, "\xB7 circling")))), /*#__PURE__*/React.createElement("button", {
    onClick: () => newIssue(),
    style: {
      all: "unset",
      cursor: "pointer",
      display: "block",
      padding: "12px 16px",
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "+ New issue")), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 20,
      display: "grid",
      gridTemplateColumns: wide ? "minmax(0,1fr) 360px" : "minmax(0,1fr)",
      gap: 20,
      alignContent: "start"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 16,
      minWidth: 0
    }
  }, /*#__PURE__*/React.createElement("input", {
    value: cur.title,
    onChange: e => update({
      title: e.target.value
    }),
    placeholder: "Describe the issue in one line",
    style: {
      all: "unset",
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-md)",
      fontWeight: 400,
      lineHeight: 1.1,
      letterSpacing: 0,
      textTransform: "uppercase",
      color: "var(--phosphor)",
      borderBottom: "1px dashed var(--border-soft)",
      paddingBottom: 6
    }
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Severity",
    value: cur.severity,
    onChange: e => update({
      severity: e.target.value
    }),
    options: ["blocker", "major", "minor", "polish"]
  }), /*#__PURE__*/React.createElement(Select, {
    label: "Area",
    value: cur.area,
    onChange: e => update({
      area: e.target.value
    }),
    options: ["Pass panel", "Charts", "Filters", "Theme", "Other"]
  }), /*#__PURE__*/React.createElement(Select, {
    label: "Status",
    value: cur.status,
    onChange: e => update({
      status: e.target.value
    }),
    options: ["open", "sent", "fixed", "verified", "won't fix"]
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "flex-end",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 240px"
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Screenshot",
    value: cur.capture || "",
    onChange: e => attach(e.target.value),
    options: [{
      value: "",
      label: "None attached"
    }, ...captures.map(c => ({
      value: c.id,
      label: c.time + " · " + c.name.replace("Screenshot ", "")
    }))]
  })), cap && /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: pinMode ? "primary" : "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "MapPin"
    }),
    onClick: () => setPinMode(!pinMode)
  }, pinMode ? "Click to place" : "Add pin")), cap ? /*#__PURE__*/React.createElement(Shot, {
    cap: cap,
    pins: cur.pins,
    activePin: activePin,
    onPin: setActivePin,
    onAddPin: pinMode ? (x, y) => {
      update({
        pins: [...cur.pins, {
          x,
          y,
          note: ""
        }]
      });
      setActivePin(cur.pins.length);
      setPinMode(false);
    } : undefined
  }) : /*#__PURE__*/React.createElement("div", {
    style: {
      border: "2px dashed var(--border-default)",
      padding: "28px 16px",
      textAlign: "center",
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "No screenshot \xB7 paste \u2318V, drop a file, or pick from the inbox"), cur.pins.map((p, i) => /*#__PURE__*/React.createElement("div", {
    key: i,
    style: {
      display: "flex",
      gap: 10,
      alignItems: "center",
      padding: "2px 0"
    }
  }, /*#__PURE__*/React.createElement("span", {
    onClick: () => setActivePin(i),
    style: {
      width: 20,
      height: 20,
      flex: "none",
      borderRadius: "50%",
      background: activePin === i ? "var(--accent)" : "var(--ink-1)",
      color: "var(--paper-1)",
      fontFamily: "var(--font-mono)",
      fontSize: 10.5,
      fontWeight: 600,
      display: "grid",
      placeItems: "center",
      cursor: "pointer"
    }
  }, i + 1), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1
    }
  }, /*#__PURE__*/React.createElement(Input, {
    value: p.note,
    placeholder: "What's wrong here?",
    onFocus: () => setActivePin(i),
    onChange: e => update({
      pins: cur.pins.map((q, j) => j === i ? {
        ...q,
        note: e.target.value
      } : q)
    })
  })), /*#__PURE__*/React.createElement("button", {
    "aria-label": "Remove pin",
    onClick: () => {
      update({
        pins: cur.pins.filter((_, j) => j !== i)
      });
      setActivePin(null);
    },
    style: {
      all: "unset",
      cursor: "pointer",
      color: "var(--text-faint)",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "X"
  }))))), /*#__PURE__*/React.createElement(CapturedContext, {
    issue: cur,
    include: withConsole,
    setInclude: setWithConsole
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement(ReviewArea, {
    label: "Expected",
    value: cur.expected,
    onChange: v => update({
      expected: v
    }),
    placeholder: "What should happen"
  }), /*#__PURE__*/React.createElement(ReviewArea, {
    label: "Actual",
    value: cur.actual,
    onChange: v => update({
      actual: v
    }),
    placeholder: "What happens instead"
  })), /*#__PURE__*/React.createElement(ReproSteps, {
    steps: cur.repro || [],
    onChange: setRepro,
    toast: toast
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      alignItems: "center",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: kitMono
  }, "Context"), cur.docs.map(id => {
    const d = docs.find(x => x.id === id);
    return /*#__PURE__*/React.createElement(Tag, {
      key: id,
      onRemove: () => update({
        docs: cur.docs.filter(x => x !== id)
      })
    }, d.path);
  }), /*#__PURE__*/React.createElement("select", {
    value: "",
    onChange: e => e.target.value && update({
      docs: [...cur.docs, e.target.value]
    }),
    style: {
      all: "unset",
      cursor: "pointer",
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, /*#__PURE__*/React.createElement("option", {
    value: ""
  }, "+ Attach doc"), docs.filter(d => !cur.docs.includes(d.id)).map(d => /*#__PURE__*/React.createElement("option", {
    key: d.id,
    value: d.id
  }, d.path)))), /*#__PURE__*/React.createElement(SpendLine, {
    issue: cur
  }), /*#__PURE__*/React.createElement(IssueHistory, {
    issue: cur,
    go: go
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      minWidth: 0,
      alignSelf: "start",
      position: wide ? "sticky" : "static",
      top: 20
    }
  }, /*#__PURE__*/React.createElement(Card, {
    label: "Packet for Claude Code",
    labelRight: cur.sent ? /*#__PURE__*/React.createElement(Badge, {
      tone: "purple"
    }, "Sent \u2192 ", cur.sent) : /*#__PURE__*/React.createElement(Badge, null, "Draft"),
    padded: false
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 12,
      borderBottom: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Template",
    value: tpl,
    onChange: e => setTpl(e.target.value),
    options: window.SMFeatures.templates.map(t => ({
      value: t.id,
      label: t.name
    }))
  })), /*#__PURE__*/React.createElement("pre", {
    style: {
      margin: 0,
      padding: 14,
      background: "var(--inverse-surface)",
      color: "var(--inverse-text)",
      fontFamily: "var(--font-mono)",
      fontSize: 12,
      lineHeight: 1.6,
      whiteSpace: "pre-wrap",
      wordBreak: "break-word",
      maxHeight: 520,
      overflow: "auto"
    }
  }, packet), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      padding: 12,
      borderTop: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Send"
    }),
    onClick: send
  }, cur.sent ? "Resend" : "Send to Claude Code"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Copy"
    }),
    onClick: copy
  }, "Copy"))))));
}
window.ReviewIssues = ReviewIssues;
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/ReviewIssues.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/ReviewLibrary.jsx
try { (() => {
function ReviewCaptures({
  captures,
  setCaptures,
  issues,
  setIssues,
  setSel,
  newIssue,
  pickTab
}) {
  const {
    Card,
    Badge,
    Select
  } = DS;
  const [show, setShow] = React.useState("All");
  const list = show === "Unassigned" ? captures.filter(c => !c.issue) : captures;
  const assign = (c, v) => {
    if (v === "__new") {
      const id = newIssue({
        capture: c.id
      });
      setCaptures(cs => cs.map(x => x.id === c.id ? {
        ...x,
        issue: id
      } : x));
      return;
    }
    setCaptures(cs => cs.map(x => x.id === c.id ? {
      ...x,
      issue: v || null
    } : x));
    if (v) setIssues(l => l.map(i => i.id === v && !i.capture ? {
      ...i,
      capture: c.id
    } : i));
  };
  return /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 20,
      display: "flex",
      flexDirection: "column",
      gap: 16
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 16,
      alignItems: "center",
      flexWrap: "wrap",
      border: "2px dashed var(--border-default)",
      padding: "14px 16px",
      background: "var(--surface-card)"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "ImagePlus",
    size: 20
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 240px"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontWeight: 500
    }
  }, "Paste (\u2318V) or drop screenshots anywhere on this page"), /*#__PURE__*/React.createElement("div", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11.5,
      color: "var(--text-muted)",
      marginTop: 2
    }
  }, "New OS screenshots land here unassigned. Attach them to an issue or start a new one.")), /*#__PURE__*/React.createElement(Badge, {
    tone: "ok",
    dot: true
  }, "Watching ~/Desktop/Screenshots"), /*#__PURE__*/React.createElement("div", {
    style: {
      width: 150
    }
  }, /*#__PURE__*/React.createElement(Select, {
    value: show,
    onChange: e => setShow(e.target.value),
    options: ["All", "Unassigned"]
  }))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))",
      gap: 20
    }
  }, list.map(c => {
    const iss = c.issue && issues.find(i => i.id === c.issue);
    return /*#__PURE__*/React.createElement(Card, {
      key: c.id,
      padded: false,
      quiet: !c.issue
    }, /*#__PURE__*/React.createElement("div", {
      onClick: () => iss && (setSel(iss.id), pickTab("issues")),
      style: {
        cursor: iss ? "pointer" : "default"
      }
    }, /*#__PURE__*/React.createElement(Shot, {
      cap: c,
      pins: iss && iss.capture === c.id ? iss.pins : [],
      compact: true
    })), /*#__PURE__*/React.createElement("div", {
      style: {
        padding: "10px 12px",
        display: "flex",
        flexDirection: "column",
        gap: 8
      }
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        gap: 8,
        alignItems: "center"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-muted)",
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap",
        flex: 1,
        minWidth: 0
      },
      title: c.name
    }, c.name), !c.issue && /*#__PURE__*/React.createElement(Badge, {
      tone: "accent"
    }, "New")), /*#__PURE__*/React.createElement(Select, {
      value: c.issue || "",
      onChange: e => assign(c, e.target.value),
      options: [{
        value: "",
        label: "Unassigned"
      }, ...issues.map(i => ({
        value: i.id,
        label: i.id + " · " + (i.title || "Untitled")
      })), {
        value: "__new",
        label: "+ New issue from this"
      }]
    })));
  })));
}
function ReviewDocs({
  docs,
  issues,
  setIssues,
  sel,
  w,
  toast
}) {
  const {
    Card,
    Input,
    Button,
    Badge
  } = DS;
  const [q, setQ] = React.useState("");
  const [cur, setCur] = React.useState(docs[0].id);
  const groups = ["Specs", "Notes", "Records", "Session logs"];
  const hits = docs.filter(d => (d.title + d.path + JSON.stringify(d.blocks)).toLowerCase().includes(q.toLowerCase()));
  const doc = docs.find(d => d.id === cur);
  const issue = issues.find(i => i.id === sel);
  const attached = issue && issue.docs.includes(doc.id);
  const mid = w >= 1100;
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: mid ? "280px minmax(0,1fr)" : "minmax(0,1fr)",
      minHeight: "100%"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      borderRight: mid ? "1px solid var(--border-soft)" : 0,
      borderBottom: mid ? 0 : "1px solid var(--border-soft)",
      padding: "16px 0",
      maxHeight: mid ? "none" : 260,
      overflow: "auto"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "0 16px 6px"
    }
  }, /*#__PURE__*/React.createElement(Input, {
    placeholder: "Search docs, notes, records\u2026",
    value: q,
    onChange: e => setQ(e.target.value)
  })), groups.map(g => {
    const items = hits.filter(d => d.group === g);
    if (!items.length) return null;
    return /*#__PURE__*/React.createElement("div", {
      key: g
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        ...kitMono,
        fontSize: 10,
        color: "var(--text-faint)",
        padding: "14px 16px 6px"
      }
    }, g), items.map(d => /*#__PURE__*/React.createElement("div", {
      key: d.id,
      onClick: () => setCur(d.id),
      style: {
        padding: "7px 16px",
        cursor: "pointer",
        borderLeft: "3px solid " + (d.id === cur ? "var(--accent)" : "transparent"),
        background: d.id === cur ? "var(--surface-hover)" : "transparent"
      }
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        fontSize: 13.5,
        fontWeight: d.id === cur ? 500 : 400
      }
    }, d.title), /*#__PURE__*/React.createElement("div", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-faint)"
      }
    }, d.path))));
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 24,
      backgroundImage: "var(--bg-dots)",
      backgroundSize: "var(--bg-dots-size)"
    }
  }, /*#__PURE__*/React.createElement(Card, {
    label: doc.path,
    labelRight: /*#__PURE__*/React.createElement("span", null, "Updated ", doc.updated),
    titleBlock: {
      left: doc.group.toUpperCase(),
      right: issue ? attached ? "ATTACHED TO " + issue.id : "NOT ATTACHED" : "—"
    },
    style: {
      maxWidth: 720
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement("h2", {
    style: {
      margin: 0,
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-lg)",
      fontWeight: 400,
      lineHeight: 1,
      letterSpacing: 0,
      textTransform: "uppercase",
      color: "var(--phosphor)"
    }
  }, doc.title), doc.blocks.map((b, i) => b.h ? /*#__PURE__*/React.createElement("div", {
    key: i,
    style: {
      ...kitMono,
      marginTop: 6
    }
  }, b.h) : b.p ? /*#__PURE__*/React.createElement("p", {
    key: i,
    style: {
      margin: 0,
      textWrap: "pretty",
      maxWidth: "62ch"
    }
  }, b.p) : /*#__PURE__*/React.createElement("ul", {
    key: i,
    style: {
      margin: 0,
      paddingLeft: 18,
      display: "flex",
      flexDirection: "column",
      gap: 4
    }
  }, b.li.map((t, j) => /*#__PURE__*/React.createElement("li", {
    key: j
  }, t)))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      borderTop: "1px solid var(--border-hair)",
      paddingTop: 14,
      flexWrap: "wrap"
    }
  }, issue && /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: attached ? "ghost" : "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: attached ? "Check" : "Paperclip"
    }),
    onClick: () => {
      if (attached) return;
      setIssues(l => l.map(i => i.id === issue.id ? {
        ...i,
        docs: [...i.docs, doc.id]
      } : i));
      toast(doc.path + " attached to " + issue.id);
    }
  }, attached ? "Attached to " + issue.id : "Attach to " + issue.id), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "ExternalLink"
    }),
    onClick: () => toast("Opening " + doc.path, "info")
  }, "Open in editor"))))));
}
Object.assign(window, {
  ReviewCaptures,
  ReviewDocs
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/ReviewLibrary.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/ReviewScreen.jsx
try { (() => {
function useWidth() {
  const [w, setW] = React.useState(window.innerWidth);
  React.useEffect(() => {
    const f = () => setW(window.innerWidth);
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return w;
}
const sevTone = {
  blocker: "danger",
  major: "warn",
  minor: "neutral",
  polish: "neutral"
};
const issueTone = {
  open: "accent",
  sent: "purple",
  fixed: "info",
  verified: "ok",
  "won't fix": "neutral"
};
const issueDefaults = {
  repro: [],
  console: [],
  network: [],
  history: [],
  tokens: 0
};
function Shot({
  cap,
  pins = [],
  onAddPin,
  activePin,
  onPin,
  compact
}) {
  if (!cap) return null;
  const click = onAddPin ? e => {
    const r = e.currentTarget.getBoundingClientRect();
    onAddPin((e.clientX - r.left) / r.width * 100, (e.clientY - r.top) / r.height * 100);
  } : undefined;
  return /*#__PURE__*/React.createElement("div", {
    onClick: click,
    style: {
      position: "relative",
      aspectRatio: `${cap.w} / ${cap.h}`,
      background: "var(--paper-2)",
      backgroundImage: cap.src ? "none" : "var(--bg-grid-fine)",
      border: compact ? 0 : "2px solid var(--border-default)",
      borderBottom: compact ? "1px solid var(--border-soft)" : undefined,
      cursor: onAddPin ? "crosshair" : "default",
      overflow: "hidden"
    }
  }, cap.src ? /*#__PURE__*/React.createElement("img", {
    src: cap.src,
    alt: cap.name,
    style: {
      width: "100%",
      height: "100%",
      objectFit: "contain",
      display: "block",
      background: "var(--paper-0)"
    }
  }) : /*#__PURE__*/React.createElement("div", {
    style: {
      position: "absolute",
      inset: 0,
      display: "grid",
      placeItems: "center",
      textAlign: "center",
      padding: 12
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: compact ? 10 : 11,
      letterSpacing: "0.06em",
      color: "var(--text-faint)",
      lineHeight: 1.6
    }
  }, "SCREENSHOT PLACEHOLDER", /*#__PURE__*/React.createElement("br", null), cap.w, " \xD7 ", cap.h)), pins.map((p, i) => /*#__PURE__*/React.createElement("button", {
    key: i,
    onClick: e => {
      e.stopPropagation();
      onPin && onPin(i);
    },
    style: {
      all: "unset",
      position: "absolute",
      left: p.x + "%",
      top: p.y + "%",
      transform: "translate(-50%,-50%)",
      width: compact ? 16 : 22,
      height: compact ? 16 : 22,
      borderRadius: "50%",
      background: activePin === i ? "var(--accent)" : "var(--ink-1)",
      color: "var(--paper-1)",
      boxShadow: "0 0 0 2px var(--paper-0), 0 0 0 3.5px " + (activePin === i ? "var(--accent)" : "var(--ink-1)"),
      fontFamily: "var(--font-mono)",
      fontSize: compact ? 9 : 11,
      fontWeight: 600,
      display: "grid",
      placeItems: "center",
      cursor: "pointer"
    }
  }, i + 1)));
}
function ReviewScreen({
  tab: routeTab,
  go,
  toast
}) {
  const {
    Button,
    Tabs,
    StatReadout
  } = DS;
  const R = window.SMReview;
  const w = useWidth();
  const [tab, setTab] = React.useState(routeTab || "issues");
  React.useEffect(() => {
    setTab(routeTab || "issues");
  }, [routeTab]);
  const F = window.SMFeatures;
  const [issues, setIssues] = React.useState(() => R.issues.map(i => ({
    ...issueDefaults,
    ...i,
    ...(F.issueExtras[i.id] || {})
  })));
  const [captures, setCaptures] = React.useState([...F.afterCaptures, ...R.captures]);
  const [batch, setBatch] = React.useState(false);
  const [cl, setCl] = React.useState(null);
  const [marks, setMarks] = React.useState({});
  const loadCl = React.useCallback((name, raw) => {
    setCl({
      name,
      raw,
      doc: window.parseChecklist(raw)
    });
    try {
      setMarks(JSON.parse(localStorage.getItem("sm-cl-" + name) || "{}"));
    } catch (e) {
      setMarks({});
    }
  }, []);
  React.useEffect(() => {
    fetch(R.checklistFile).then(r => r.text()).then(t => loadCl(R.checklistFile.split("/").pop(), t)).catch(() => {});
  }, [loadCl]);
  const setMark = (id, patch) => setMarks(m => {
    const n = {
      ...m,
      [id]: {
        ...(m[id] || {}),
        ...patch
      }
    };
    if (cl) localStorage.setItem("sm-cl-" + cl.name, JSON.stringify(n));
    return n;
  });
  const [sel, setSel] = React.useState("I-01");
  const toView = {
    issues: "review",
    checklist: "checklist",
    verify: "verify",
    captures: "captures",
    docs: "docs"
  };
  const pickTab = t => {
    setTab(t);
    go(toView[t]);
  };
  const addCapture = React.useCallback((src, name, w, h) => {
    const now = new Date().toTimeString().slice(0, 5);
    setCaptures(c => [{
      id: "c" + Date.now() + Math.random(),
      name,
      w,
      h,
      time: now,
      issue: null,
      src
    }, ...c]);
    toast("Capture added to inbox");
  }, [toast]);
  React.useEffect(() => {
    const take = files => files.filter(f => f.type.startsWith("image/")).forEach(f => {
      const src = URL.createObjectURL(f);
      const img = new Image();
      img.onload = () => addCapture(src, f.name && f.name !== "image.png" ? f.name : "Pasted " + new Date().toTimeString().slice(0, 8) + ".png", img.naturalWidth, img.naturalHeight);
      img.src = src;
    });
    const onPaste = e => take([...(e.clipboardData ? e.clipboardData.files : [])]);
    const onOver = e => e.preventDefault();
    const onDrop = e => {
      e.preventDefault();
      take([...(e.dataTransfer ? e.dataTransfer.files : [])]);
    };
    window.addEventListener("paste", onPaste);
    window.addEventListener("dragover", onOver);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("paste", onPaste);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("drop", onDrop);
    };
  }, [addCapture]);
  const newIssue = (patch = {}) => {
    const id = "I-" + String(issues.length + 1).padStart(2, "0");
    setIssues(l => [...l, {
      id,
      title: "",
      severity: "minor",
      area: "Other",
      status: "open",
      expected: "",
      actual: "",
      capture: null,
      pins: [],
      docs: [],
      sent: null,
      ...issueDefaults,
      ...patch
    }]);
    setSel(id);
    pickTab("issues");
    return id;
  };
  React.useEffect(() => {
    const p = window.SMPendingIssue;
    if (p) {
      window.SMPendingIssue = null;
      newIssue(p);
      toast("Issue created from note", "info");
    }
  }, []);
  const sendBatch = (ids, tpl) => {
    setIssues(l => l.map(i => ids.includes(i.id) ? {
      ...i,
      status: "sent",
      sent: "S-0144"
    } : i));
    setBatch(false);
    toast(ids.length + " issues sent in order · " + F.templates.find(t => t.id === tpl).name + " · S-0144");
  };
  const openCount = issues.filter(i => i.status === "open").length;
  const clItems = cl ? cl.doc.items : [];
  const done = clItems.filter(i => marks[i.id] && marks[i.id].state).length;
  const inbox = captures.filter(c => !c.issue).length;
  const retest = issues.filter(i => i.status === "fixed").length;
  const shared = {
    issues,
    setIssues,
    captures,
    setCaptures,
    cl,
    marks,
    setMark,
    loadCl,
    sel,
    setSel,
    newIssue,
    w,
    toast,
    docs: R.docs,
    review: R.review,
    pickTab,
    go
  };
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Review", R.review.id],
    actions: /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      variant: "secondary",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Plus"
      }),
      onClick: () => newIssue()
    }, "New issue"), /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Send"
      }),
      onClick: () => setBatch(true)
    }, "Send open to Claude"))
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "18px 20px 0",
      display: "flex",
      flexWrap: "wrap",
      gap: "16px 32px",
      alignItems: "flex-end"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      minWidth: 0
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: kitMono
  }, R.review.id, " \xB7 ", R.review.project, " \xB7 ", R.review.branch, " @ ", R.review.commit), /*#__PURE__*/React.createElement("h1", {
    style: {
      margin: "6px 0 0",
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-lg)",
      fontWeight: 400,
      lineHeight: 1,
      letterSpacing: 0,
      textTransform: "uppercase",
      color: "var(--phosphor)"
    }
  }, R.review.title)), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 28,
      marginLeft: "auto"
    }
  }, /*#__PURE__*/React.createElement(StatReadout, {
    label: "Open issues",
    value: openCount
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Checklist",
    value: done + "/" + clItems.length
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Re-test",
    value: retest
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Inbox",
    value: inbox,
    unit: "new"
  }))), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "14px 20px 0"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      overflowX: "auto",
      overflowY: "hidden",
      paddingBottom: 2,
      scrollbarWidth: "none"
    }
  }, /*#__PURE__*/React.createElement(Tabs, {
    style: {
      minWidth: "max-content"
    },
    value: tab,
    onChange: pickTab,
    tabs: [{
      value: "issues",
      label: "Issues",
      count: issues.length
    }, {
      value: "checklist",
      label: "Checklist",
      count: clItems.length
    }, {
      value: "verify",
      label: "Verify",
      count: retest
    }, {
      value: "captures",
      label: "Captures",
      count: captures.length
    }, {
      value: "docs",
      label: "Docs",
      count: R.docs.length
    }]
  }))), /*#__PURE__*/React.createElement("main", {
    style: {
      flex: 1,
      minHeight: 0,
      overflow: "auto"
    }
  }, tab === "issues" && /*#__PURE__*/React.createElement(ReviewIssues, shared), tab === "checklist" && /*#__PURE__*/React.createElement(ReviewChecklist, shared), tab === "verify" && /*#__PURE__*/React.createElement(ReviewVerify, shared), tab === "captures" && /*#__PURE__*/React.createElement(ReviewCaptures, shared), tab === "docs" && /*#__PURE__*/React.createElement(ReviewDocs, shared)), /*#__PURE__*/React.createElement(BatchSendDialog, {
    open: batch,
    onClose: () => setBatch(false),
    issues: issues,
    onSend: sendBatch
  }));
}
Object.assign(window, {
  ReviewScreen,
  Shot,
  sevTone,
  issueTone,
  issueDefaults
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/ReviewScreen.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/ReviewVerify.jsx
try { (() => {
function CompareView({
  before,
  after
}) {
  const {
    Button
  } = DS;
  const [mode, setMode] = React.useState("side");
  const [pos, setPos] = React.useState(50);
  const ratio = before ? before.w + " / " + before.h : "16 / 10";
  const layer = (cap, label, tint) => /*#__PURE__*/React.createElement("div", {
    style: {
      position: "absolute",
      inset: 0,
      background: tint,
      backgroundImage: cap && cap.src ? "none" : "var(--bg-grid-fine)"
    }
  }, cap && cap.src && /*#__PURE__*/React.createElement("img", {
    src: cap.src,
    alt: cap.name,
    style: {
      width: "100%",
      height: "100%",
      objectFit: "contain",
      display: "block"
    }
  }), !(cap && cap.src) && /*#__PURE__*/React.createElement("div", {
    style: {
      position: "absolute",
      inset: 0,
      display: "grid",
      placeItems: "center",
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)",
      letterSpacing: "0.06em",
      textAlign: "center",
      lineHeight: 1.6
    }
  }, cap ? "SCREENSHOT PLACEHOLDER" : "NO AFTER SCREENSHOT YET", /*#__PURE__*/React.createElement("br", null), cap ? cap.time + " · " + cap.w + " × " + cap.h : "PASTE ⌘V OR PICK ONE BELOW"), /*#__PURE__*/React.createElement("span", {
    style: {
      position: "absolute",
      top: 8,
      left: label === "BEFORE" ? 8 : "auto",
      right: label === "AFTER" ? 8 : "auto",
      fontFamily: "var(--font-display)",
      fontSize: 20,
      lineHeight: 1,
      padding: "2px 8px",
      background: label === "AFTER" ? "var(--phosphor)" : "var(--purple)",
      color: label === "AFTER" ? "var(--void)" : "var(--grey-bright)"
    }
  }, label));
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 10
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: mode === "side" ? "primary" : "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Columns2"
    }),
    onClick: () => setMode("side")
  }, "Side by side"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: mode === "slider" ? "primary" : "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "SquareSplitHorizontal"
    }),
    onClick: () => setMode("slider")
  }, "Slider")), mode === "side" ? /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))",
      gap: 12
    }
  }, [[before, "BEFORE", "var(--paper-2)"], [after, "AFTER", "var(--paper-0)"]].map(([c, l, t]) => /*#__PURE__*/React.createElement("div", {
    key: l,
    style: {
      position: "relative",
      aspectRatio: ratio,
      border: "2px solid " + (l === "AFTER" ? "var(--phosphor)" : "var(--border-default)"),
      overflow: "hidden"
    }
  }, layer(c, l, t)))) : /*#__PURE__*/React.createElement("div", {
    style: {
      position: "relative",
      aspectRatio: ratio,
      border: "2px solid var(--border-default)",
      overflow: "hidden",
      userSelect: "none"
    }
  }, layer(before, "BEFORE", "var(--paper-2)"), /*#__PURE__*/React.createElement("div", {
    style: {
      position: "absolute",
      inset: 0,
      clipPath: `inset(0 0 0 ${pos}%)`
    }
  }, layer(after, "AFTER", "var(--paper-0)")), /*#__PURE__*/React.createElement("div", {
    style: {
      position: "absolute",
      top: 0,
      bottom: 0,
      left: pos + "%",
      width: 0,
      borderLeft: "2px solid var(--phosphor)",
      pointerEvents: "none"
    }
  }), /*#__PURE__*/React.createElement("input", {
    type: "range",
    min: "0",
    max: "100",
    value: pos,
    onChange: e => setPos(+e.target.value),
    "aria-label": "Compare position",
    style: {
      position: "absolute",
      inset: 0,
      width: "100%",
      height: "100%",
      opacity: 0,
      cursor: "ew-resize",
      margin: 0
    }
  })));
}
function ReviewVerify({
  issues,
  setIssues,
  captures,
  cl,
  marks,
  setMark,
  setSel,
  pickTab,
  w,
  toast
}) {
  const {
    Card,
    Badge,
    Button,
    Select,
    Input
  } = DS;
  const queue = issues.filter(i => i.status === "fixed");
  const failedSteps = cl ? cl.doc.items.filter(it => marks[it.id] && marks[it.id].state === "fail") : [];
  const [cur, setCur] = React.useState(queue[0] ? queue[0].id : null);
  const [why, setWhy] = React.useState("");
  const issue = issues.find(i => i.id === cur && i.status === "fixed") || queue[0];
  const before = issue && captures.find(c => c.id === issue.capture);
  const afterId = issue && issue.verify && issue.verify.after;
  const after = afterId && captures.find(c => c.id === afterId);
  const lastFix = issue && (issue.history || []).slice(-1)[0];
  const update = patch => setIssues(l => l.map(i => i.id === issue.id ? {
    ...i,
    ...patch
  } : i));
  const verified = () => {
    update({
      status: "verified"
    });
    toast(issue.id + " verified");
    setWhy("");
  };
  const reopen = () => {
    const t = new Date().toTimeString().slice(0, 5);
    update({
      status: "open",
      sent: null,
      actual: why ? why + "\n\n(Previous: " + issue.actual + ")" : issue.actual,
      history: [...(issue.history || []), {
        session: "manual",
        when: "Today · " + t,
        summary: "Re-test failed" + (why ? ": " + why : "."),
        files: [],
        tokens: 0,
        result: "still broken"
      }]
    });
    toast(issue.id + " reopened", "warn");
    setWhy("");
  };
  const mid = w >= 1100;
  return /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: mid ? "280px minmax(0,1fr)" : "minmax(0,1fr)",
      minHeight: "100%"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      borderRight: mid ? "1px solid var(--border-soft)" : 0,
      borderBottom: mid ? 0 : "1px solid var(--border-soft)",
      overflow: "auto",
      maxHeight: mid ? "none" : 260
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      padding: "14px 16px 8px"
    }
  }, "Fixed \xB7 waiting for you \xB7 ", queue.length), !queue.length && /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "0 16px 12px",
      fontSize: 13,
      color: "var(--text-faint)"
    }
  }, "Nothing to re-test. Issues land here when Claude marks them fixed."), queue.map(i => /*#__PURE__*/React.createElement("div", {
    key: i.id,
    onClick: () => {
      setCur(i.id);
      setWhy("");
    },
    style: {
      padding: "11px 16px",
      cursor: "pointer",
      borderLeft: "3px solid " + (issue && i.id === issue.id ? "var(--accent)" : "transparent"),
      background: issue && i.id === issue.id ? "var(--surface-hover)" : "transparent",
      borderBottom: "1px solid var(--border-hair)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, i.id), /*#__PURE__*/React.createElement(Badge, {
    tone: sevTone[i.severity]
  }, i.severity), /*#__PURE__*/React.createElement("span", {
    style: {
      marginLeft: "auto",
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, (i.history || []).slice(-1)[0] ? (i.history || []).slice(-1)[0].session : "")), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      fontWeight: 500,
      marginTop: 6
    }
  }, i.title))), /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      padding: "18px 16px 8px"
    }
  }, "Failed steps to re-run \xB7 ", failedSteps.length), !failedSteps.length && /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "0 16px 12px",
      fontSize: 13,
      color: "var(--text-faint)"
    }
  }, "No failed steps in ", cl ? cl.name.slice(0, 2) === "04" ? "round 04" : "this checklist" : "the checklist", "."), failedSteps.map(it => /*#__PURE__*/React.createElement("div", {
    key: it.id,
    style: {
      padding: "8px 16px",
      borderBottom: "1px solid var(--border-hair)",
      display: "flex",
      flexDirection: "column",
      gap: 6
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      alignItems: "baseline"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      fontWeight: 600,
      background: "var(--danger)",
      color: "var(--void)",
      padding: "0 5px"
    }
  }, it.id), /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13
    }
  }, it.title.replace(/\*\*|`/g, ""))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    onClick: () => {
      setMark(it.id, {
        state: "pass"
      });
      toast(it.id + " now passes");
    }
  }, "Passes now"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    onClick: () => pickTab("checklist")
  }, "Open step"))))), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: 20,
      display: "flex",
      flexDirection: "column",
      gap: 18,
      minWidth: 0,
      maxWidth: 1100
    }
  }, !issue ? /*#__PURE__*/React.createElement("div", {
    style: {
      border: "2px dashed var(--border-default)",
      padding: 32,
      textAlign: "center",
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "Re-test queue is empty") : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 12,
      alignItems: "flex-end",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 320px",
      minWidth: 0
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: kitMono
  }, issue.id, " \xB7 fixed in ", lastFix ? lastFix.session : "—"), /*#__PURE__*/React.createElement("h2", {
    style: {
      margin: "6px 0 0",
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-md)",
      fontWeight: 400,
      lineHeight: 1.1,
      textTransform: "uppercase",
      color: "var(--phosphor)"
    }
  }, issue.title)), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "ArrowUpRight"
    }),
    onClick: () => {
      setSel(issue.id);
      pickTab("issues");
    }
  }, "Open issue")), /*#__PURE__*/React.createElement(CompareView, {
    before: before,
    after: after
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "flex-end",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 260px"
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "After screenshot",
    value: afterId || "",
    onChange: e => update({
      verify: {
        ...(issue.verify || {}),
        after: e.target.value || null
      }
    }),
    options: [{
      value: "",
      label: "None yet"
    }, ...captures.filter(c => c.id !== issue.capture).map(c => ({
      value: c.id,
      label: c.time + " · " + c.name.replace("Screenshot ", "") + (c.issue ? "" : " · new")
    }))]
  }))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))",
      gap: 16
    }
  }, /*#__PURE__*/React.createElement(Card, {
    quiet: true,
    label: "What should be true now"
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8,
      fontSize: 13.5
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      textWrap: "pretty"
    }
  }, issue.expected), (issue.repro || []).length > 0 && /*#__PURE__*/React.createElement("ol", {
    style: {
      margin: 0,
      paddingLeft: 20,
      color: "var(--text-muted)",
      fontSize: 13
    }
  }, issue.repro.map((s, k) => /*#__PURE__*/React.createElement("li", {
    key: k
  }, s))))), /*#__PURE__*/React.createElement(Card, {
    quiet: true,
    label: "What Claude changed"
  }, lastFix ? /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      textWrap: "pretty"
    }
  }, lastFix.summary), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 6,
      flexWrap: "wrap"
    }
  }, lastFix.files.map(f => /*#__PURE__*/React.createElement("span", {
    key: f,
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--lavender)",
      border: "1px solid var(--border-soft)",
      padding: "1px 6px"
    }
  }, f)))) : /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13,
      color: "var(--text-faint)"
    }
  }, "No session recorded"))), /*#__PURE__*/React.createElement("div", {
    style: {
      borderTop: "2px solid var(--border-default)",
      paddingTop: 16,
      display: "flex",
      gap: 12,
      alignItems: "flex-end",
      flexWrap: "wrap"
    }
  }, /*#__PURE__*/React.createElement(Button, {
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Check"
    }),
    onClick: verified
  }, "Verified"), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: "1 1 260px"
    }
  }, /*#__PURE__*/React.createElement(Input, {
    label: "Still broken? What you see now",
    placeholder: "Countdown still wraps at 1280px",
    value: why,
    onChange: e => setWhy(e.target.value)
  })), /*#__PURE__*/React.createElement(Button, {
    variant: "danger",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "RotateCcw"
    }),
    onClick: reopen
  }, "Still broken")))));
}
Object.assign(window, {
  ReviewVerify,
  CompareView
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/ReviewVerify.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/SessionScreen.jsx
try { (() => {
function SessionScreen({
  toast
}) {
  const {
    Card,
    Badge,
    Button,
    IconButton,
    Tabs,
    Input,
    SpecTable,
    Meter,
    LogStream,
    Tooltip
  } = DS;
  const d = window.SMData;
  const [tab, setTab] = React.useState("transcript");
  const [lines, setLines] = React.useState(d.transcript);
  const [msg, setMsg] = React.useState("");
  const [active, setActive] = React.useState("S-0142");
  const [w, setW] = React.useState(window.innerWidth);
  React.useEffect(() => {
    const f = () => setW(window.innerWidth);
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  const wide = w >= 1280,
    mid = w >= 1000;
  const send = () => {
    if (!msg.trim()) return;
    const t = new Date().toTimeString().slice(0, 8);
    setLines(l => [...l, {
      time: t,
      kind: "user",
      text: msg
    }, {
      time: t,
      kind: "agent",
      text: "Queued. Working on it."
    }]);
    setMsg("");
  };
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Sessions", active],
    actions: /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Tooltip, {
      label: "Pause agent"
    }, /*#__PURE__*/React.createElement(IconButton, {
      label: "Pause",
      size: "sm"
    }, /*#__PURE__*/React.createElement(Icon, {
      name: "Pause"
    }))), /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      variant: "secondary",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "Brain"
      }),
      onClick: () => toast("Memory M-128 saved from S-0142")
    }, "Save to memory"), /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      variant: "danger",
      onClick: () => toast("Session stopped", "warn")
    }, "Stop"))
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1,
      minHeight: 0,
      display: "grid",
      gridTemplateColumns: wide ? "240px minmax(0,1fr) 260px" : mid ? "220px minmax(0,1fr)" : "minmax(0,1fr)",
      overflow: wide ? "hidden" : "auto"
    }
  }, /*#__PURE__*/React.createElement("aside", {
    style: {
      borderRight: "1px solid var(--border-soft)",
      overflow: "auto",
      display: mid ? "block" : "none"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      padding: "14px 16px 8px"
    }
  }, "Sessions"), d.sessions.map(s => /*#__PURE__*/React.createElement("div", {
    key: s.id,
    onClick: () => setActive(s.id),
    style: {
      padding: "10px 16px",
      cursor: "pointer",
      borderLeft: "3px solid " + (active === s.id ? "var(--accent)" : "transparent"),
      background: active === s.id ? "var(--surface-hover)" : "transparent",
      borderBottom: "1px solid var(--border-hair)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, s.id, " \xB7 ", s.started), /*#__PURE__*/React.createElement(Badge, {
    tone: statusTone[s.status],
    dot: true
  }, statusLabel[s.status])), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      fontWeight: 500,
      marginTop: 4
    }
  }, s.title), /*#__PURE__*/React.createElement("div", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-muted)",
      marginTop: 2
    }
  }, s.project)))), /*#__PURE__*/React.createElement("section", {
    style: {
      display: "flex",
      flexDirection: "column",
      minHeight: wide ? 0 : 460,
      minWidth: 0,
      padding: "0 20px 20px",
      gap: 14
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      overflowX: "auto",
      overflowY: "hidden",
      paddingBottom: 2,
      flex: "none",
      scrollbarWidth: "none"
    }
  }, /*#__PURE__*/React.createElement(Tabs, {
    style: {
      minWidth: "max-content"
    },
    value: tab,
    onChange: setTab,
    tabs: [{
      value: "transcript",
      label: "Transcript",
      count: lines.length
    }, {
      value: "tools",
      label: "Tool calls",
      count: 17
    }, {
      value: "diff",
      label: "Diff",
      count: 1
    }, {
      value: "raw",
      label: "Raw output"
    }]
  })), tab === "diff" ? /*#__PURE__*/React.createElement(LogStream, {
    inverse: true,
    style: {
      flex: 1
    },
    lines: [{
      time: "L41",
      kind: "tool",
      text: "  export function isExpired(t: Token) {"
    }, {
      time: "L42",
      kind: "error",
      text: "-   return t.exp < Date.now();"
    }, {
      time: "L42",
      kind: "ok",
      text: "+   const expMs = t.exp * 1000;"
    }, {
      time: "L43",
      kind: "ok",
      text: "+   return expMs < Date.now();"
    }, {
      time: "L44",
      kind: "tool",
      text: "  }"
    }]
  }) : tab === "raw" ? /*#__PURE__*/React.createElement(LogStream, {
    inverse: true,
    style: {
      flex: 1
    },
    lines: [{
      time: "14:02:28",
      kind: "tool",
      text: "$ pnpm test src/auth"
    }, {
      time: "14:02:33",
      kind: "warn",
      text: "deprecated: jest.useFakeTimers('legacy')"
    }, {
      time: "14:02:35",
      kind: "ok",
      text: "Tests: 12 passed, 12 total"
    }]
  }) : /*#__PURE__*/React.createElement(LogStream, {
    style: {
      flex: 1
    },
    lines: tab === "tools" ? lines.filter(l => l.kind === "tool") : lines
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 10,
      alignItems: "flex-end"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1
    }
  }, /*#__PURE__*/React.createElement(Input, {
    placeholder: "Message Claude Code\u2026",
    value: msg,
    onChange: e => setMsg(e.target.value),
    onKeyDown: e => e.key === "Enter" && send()
  })), /*#__PURE__*/React.createElement(Button, {
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "CornerDownLeft"
    }),
    onClick: send
  }, "Send"))), /*#__PURE__*/React.createElement("aside", {
    style: {
      borderLeft: wide ? "1px solid var(--border-soft)" : 0,
      borderTop: wide ? 0 : "1px solid var(--border-soft)",
      gridColumn: wide ? "auto" : "1 / -1",
      padding: 16,
      display: wide ? "flex" : "grid",
      gridTemplateColumns: wide ? undefined : "repeat(auto-fit,minmax(240px,1fr))",
      flexDirection: "column",
      gap: 16,
      overflow: wide ? "auto" : "visible",
      alignItems: "start"
    }
  }, /*#__PURE__*/React.createElement(Card, {
    label: "Session",
    labelRight: /*#__PURE__*/React.createElement(Badge, {
      tone: "accent",
      dot: true
    }, "Running"),
    titleBlock: {
      left: "S-0142",
      right: "orbit-api"
    }
  }, /*#__PURE__*/React.createElement(SpecTable, {
    rows: [{
      label: "Agent",
      value: "Claude Code"
    }, {
      label: "Model",
      value: "claude-sonnet"
    }, {
      label: "Branch",
      value: "feat/token-refresh"
    }, {
      label: "Tool calls",
      value: "17"
    }, {
      label: "Files changed",
      value: "1",
      tone: "accent"
    }, {
      label: "Tests",
      value: "12/12",
      tone: "ok"
    }]
  })), /*#__PURE__*/React.createElement(Meter, {
    label: "Context window",
    value: 48.2,
    max: 200,
    unit: "k",
    limit: 160
  }), /*#__PURE__*/React.createElement(Card, {
    quiet: true,
    label: "Memory in context"
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8,
      fontSize: 13
    }
  }, d.memory.slice(0, 3).map(m => /*#__PURE__*/React.createElement("div", {
    key: m.id,
    style: {
      display: "flex",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)",
      flex: "none"
    }
  }, m.id), /*#__PURE__*/React.createElement("span", null, m.title))))))));
}
window.SessionScreen = SessionScreen;
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/SessionScreen.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/Shell.jsx
try { (() => {
const DS = window.SimplexMindDesignSystem_857029;
const Picto = p => DS.Pictogram ? React.createElement(DS.Pictogram, p) : null;
function Icon({
  name,
  size = 16
}) {
  const lib = window.lucide && window.lucide.icons;
  const node = lib && lib[name];
  if (!node) return /*#__PURE__*/React.createElement("span", {
    style: {
      width: size,
      height: size,
      display: "inline-block"
    }
  });
  const kids = typeof node[0] === "string" ? node[2] : node;
  return /*#__PURE__*/React.createElement("svg", {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: "2",
    strokeLinecap: "square",
    strokeLinejoin: "miter",
    style: {
      flex: "none"
    }
  }, kids.map(([tag, attrs], i) => React.createElement(tag, {
    key: i,
    ...attrs
  })));
}
const statusTone = {
  ok: "ok",
  warn: "warn",
  danger: "danger",
  running: "accent",
  error: "danger",
  done: "neutral"
};
const statusLabel = {
  ok: "Nominal",
  warn: "Attention",
  danger: "Fault",
  running: "Running",
  error: "Error",
  done: "Done"
};
const kitMono = {
  fontFamily: "var(--font-mono)",
  fontSize: 10.5,
  fontWeight: 500,
  letterSpacing: "var(--tracking-label)",
  textTransform: "uppercase",
  color: "var(--text-label)"
};
function TopBar({
  crumbs,
  actions
}) {
  return /*#__PURE__*/React.createElement("header", {
    style: {
      height: 52,
      flex: "none",
      display: "flex",
      alignItems: "center",
      gap: 16,
      padding: "0 20px",
      borderBottom: "2px solid var(--border-default)",
      background: "var(--surface-page)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontFamily: "var(--font-display)",
      fontSize: 24,
      lineHeight: 1,
      color: "var(--phosphor)",
      textTransform: "uppercase",
      display: "flex",
      alignItems: "center",
      gap: 0,
      flex: "1 1 auto",
      minWidth: 0,
      whiteSpace: "nowrap",
      overflow: "hidden",
      textOverflow: "ellipsis"
    }
  }, /*#__PURE__*/React.createElement("span", null, "READY. LOAD \""), crumbs.slice(1).map((c, i) => /*#__PURE__*/React.createElement(React.Fragment, {
    key: i
  }, i > 0 && /*#__PURE__*/React.createElement("span", {
    style: {
      color: "var(--lavender)"
    }
  }, "/"), /*#__PURE__*/React.createElement("span", null, c))), /*#__PURE__*/React.createElement("span", null, "\",8,1"), /*#__PURE__*/React.createElement("span", {
    style: {
      display: "inline-block",
      width: 10,
      height: 18,
      background: "var(--phosphor)",
      marginLeft: 8,
      animation: "spx-blink var(--dur-blink) steps(1,end) infinite"
    }
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      marginLeft: "auto",
      flex: "none",
      display: "flex",
      gap: 10,
      alignItems: "center",
      whiteSpace: "nowrap"
    }
  }, actions));
}
function Shell({
  view,
  setView,
  children
}) {
  const {
    SideNav,
    Badge
  } = DS;
  const d = window.SMData;
  return /*#__PURE__*/React.createElement("div", {
    style: {
      height: "100vh",
      boxSizing: "border-box",
      padding: 12,
      background: "var(--surface-bezel)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      height: "100%",
      background: "var(--surface-page)",
      overflow: "hidden"
    }
  }, /*#__PURE__*/React.createElement(SideNav, {
    value: view,
    onChange: setView,
    sections: [{
      items: [{
        value: "overview",
        label: "Overview",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "LayoutGrid"
        })
      }]
    }, {
      title: "Review · R-018",
      items: [{
        value: "review",
        label: "Issues",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "MessageSquareWarning"
        })
      }, {
        value: "checklist",
        label: "Checklist",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "ListChecks"
        })
      }, {
        value: "verify",
        label: "Verify",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "CopyCheck"
        })
      }, {
        value: "captures",
        label: "Captures",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "Images"
        })
      }, {
        value: "docs",
        label: "Docs & notes",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "FileText"
        })
      }]
    }, {
      title: "Workspace",
      items: [{
        value: "board",
        label: "Board",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "SquareKanban"
        })
      }, {
        value: "rounds",
        label: "Rounds",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "History"
        })
      }, {
        value: "notes",
        label: "Notes",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "NotebookPen"
        })
      }, {
        value: "session",
        label: "Sessions",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "SquareTerminal"
        }),
        count: d.sessions.length
      }, {
        value: "memory",
        label: "Memory",
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "Brain"
        }),
        count: 128
      }]
    }, {
      title: "Projects",
      items: d.projects.map(p => ({
        value: "p-" + p.id,
        label: p.name,
        icon: /*#__PURE__*/React.createElement(Icon, {
          name: "Folder"
        })
      }))
    }],
    footer: /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        flexDirection: "column",
        gap: 8
      }
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        gap: 10,
        alignItems: "flex-end"
      }
    }, /*#__PURE__*/React.createElement(Picto, {
      kind: "laptop",
      highlight: true
    }), /*#__PURE__*/React.createElement(Picto, {
      kind: "rack",
      future: true
    })), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement(Badge, {
      tone: "ok",
      dot: true
    }, "Claude Code linked")), /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-display)",
        fontSize: 18,
        color: "var(--lavender)"
      }
    }, "64K RAM SYSTEM \xB7 38911 BYTES FREE"), /*#__PURE__*/React.createElement("span", {
      style: {
        ...kitMono,
        fontSize: 10,
        color: "var(--text-faint)"
      }
    }, "v0.4 \xB7 localhost:4317"))
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1,
      minWidth: 0,
      display: "flex",
      flexDirection: "column"
    }
  }, children)));
}
Object.assign(window, {
  DS,
  Picto,
  Icon,
  TopBar,
  Shell,
  statusTone,
  statusLabel,
  kitMono
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/Shell.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/WorkspaceScreens.jsx
try { (() => {
const boardCols = [{
  v: "open",
  label: "Open",
  tone: "accent"
}, {
  v: "sent",
  label: "Sent to Claude",
  tone: "purple"
}, {
  v: "fixed",
  label: "Fixed · re-test",
  tone: "info"
}, {
  v: "verified",
  label: "Verified",
  tone: "ok"
}];
function BoardScreen({
  go,
  toast
}) {
  const {
    Badge,
    Select,
    Button
  } = DS;
  const F = window.SMFeatures;
  const [cards, setCards] = React.useState(() => {
    try {
      return JSON.parse(localStorage.getItem("sm-board")) || F.tickets;
    } catch (e) {
      return F.tickets;
    }
  });
  const [proj, setProj] = React.useState("All projects");
  const [drag, setDrag] = React.useState(null);
  const [over, setOver] = React.useState(null);
  const save = n => {
    setCards(n);
    localStorage.setItem("sm-board", JSON.stringify(n));
  };
  const move = (id, status) => {
    const c = cards.find(x => x.id === id);
    if (!c || c.status === status) return;
    save(cards.map(x => x.id === id ? {
      ...x,
      status
    } : x));
    toast(c.ticket + " → " + boardCols.find(b => b.v === status).label, "info");
  };
  const projects = ["All projects", ...Array.from(new Set(cards.map(c => c.project)))];
  const shown = cards.filter(c => proj === "All projects" || c.project === proj);
  const spend = shown.reduce((s, c) => s + c.tokens, 0);
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Board"],
    actions: /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      variant: "ghost",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "RotateCcw"
      }),
      onClick: () => {
        localStorage.removeItem("sm-board");
        setCards(F.tickets);
      }
    }, "Reset demo")
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      padding: "14px 20px",
      display: "flex",
      gap: 20,
      alignItems: "flex-end",
      flexWrap: "wrap",
      borderBottom: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      width: 200
    }
  }, /*#__PURE__*/React.createElement(Select, {
    label: "Project",
    value: proj,
    onChange: e => setProj(e.target.value),
    options: projects
  })), /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      paddingBottom: 8
    }
  }, shown.length, " tickets \xB7 ", spend.toFixed(1), "k tokens \xB7 drag cards between columns")), /*#__PURE__*/React.createElement("main", {
    style: {
      flex: 1,
      minHeight: 0,
      overflow: "auto",
      padding: 20
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(4,minmax(230px,1fr))",
      gap: 16,
      minWidth: 960,
      alignItems: "start"
    }
  }, boardCols.map(col => {
    const list = shown.filter(c => c.status === col.v);
    return /*#__PURE__*/React.createElement("div", {
      key: col.v,
      onDragOver: e => {
        e.preventDefault();
        setOver(col.v);
      },
      onDragLeave: () => setOver(null),
      onDrop: e => {
        e.preventDefault();
        move(drag, col.v);
        setDrag(null);
        setOver(null);
      },
      style: {
        border: "2px " + (over === col.v ? "dashed var(--phosphor)" : "solid var(--border-hair)"),
        minHeight: 320,
        display: "flex",
        flexDirection: "column"
      }
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        alignItems: "center",
        gap: 8,
        padding: "10px 12px",
        borderBottom: "2px solid var(--border-default)"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-display)",
        fontSize: 21,
        lineHeight: 1,
        textTransform: "uppercase",
        color: "var(--phosphor)"
      }
    }, col.label), /*#__PURE__*/React.createElement("span", {
      style: {
        marginLeft: "auto"
      }
    }, /*#__PURE__*/React.createElement(Badge, {
      tone: col.tone
    }, list.length))), /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        flexDirection: "column",
        gap: 10,
        padding: 10
      }
    }, list.map(c => {
      const circling = c.attempts >= F.circleLimit.attempts || c.tokens >= F.circleLimit.tokensK;
      return /*#__PURE__*/React.createElement("div", {
        key: c.id,
        draggable: true,
        onDragStart: () => setDrag(c.id),
        onDragEnd: () => {
          setDrag(null);
          setOver(null);
        },
        onClick: () => c.review === "R-018" ? go(c.status === "fixed" ? "verify" : "review") : c.review.startsWith("Round") ? go("rounds") : go("session"),
        style: {
          border: "2px solid " + (drag === c.id ? "var(--phosphor)" : "var(--border-default)"),
          background: "var(--surface-card)",
          padding: "10px 12px",
          cursor: "grab",
          display: "flex",
          flexDirection: "column",
          gap: 8,
          opacity: drag === c.id ? 0.6 : 1
        }
      }, /*#__PURE__*/React.createElement("div", {
        style: {
          display: "flex",
          gap: 6,
          alignItems: "center",
          flexWrap: "wrap"
        }
      }, /*#__PURE__*/React.createElement("span", {
        style: {
          fontFamily: "var(--font-mono)",
          fontSize: 11,
          color: "var(--lavender)"
        }
      }, c.ticket), /*#__PURE__*/React.createElement("span", {
        style: {
          marginLeft: "auto"
        }
      }, /*#__PURE__*/React.createElement(Badge, {
        tone: sevTone[c.severity]
      }, c.severity))), /*#__PURE__*/React.createElement("div", {
        style: {
          fontSize: 13.5,
          fontWeight: 500,
          textWrap: "pretty"
        }
      }, c.title), /*#__PURE__*/React.createElement("div", {
        style: {
          display: "flex",
          gap: 12,
          alignItems: "center",
          fontFamily: "var(--font-mono)",
          fontSize: 11,
          color: "var(--text-faint)",
          flexWrap: "wrap"
        }
      }, /*#__PURE__*/React.createElement("span", null, c.project), /*#__PURE__*/React.createElement("span", {
        style: {
          display: "inline-flex",
          gap: 4,
          alignItems: "center"
        }
      }, /*#__PURE__*/React.createElement(Icon, {
        name: "Image",
        size: 12
      }), c.captures), /*#__PURE__*/React.createElement("span", {
        style: {
          display: "inline-flex",
          gap: 4,
          alignItems: "center"
        }
      }, /*#__PURE__*/React.createElement(Icon, {
        name: "RefreshCw",
        size: 12
      }), c.attempts), /*#__PURE__*/React.createElement("span", {
        style: {
          color: circling ? "var(--warn)" : undefined
        }
      }, c.tokens, "k"), /*#__PURE__*/React.createElement("span", {
        style: {
          marginLeft: "auto"
        }
      }, c.review)), circling && c.status !== "verified" && /*#__PURE__*/React.createElement(Badge, {
        tone: "warn",
        dot: true
      }, "Going in circles?"));
    }), !list.length && /*#__PURE__*/React.createElement("div", {
      style: {
        ...kitMono,
        color: "var(--text-faint)",
        padding: "8px 2px"
      }
    }, "Empty")));
  }))));
}
function RoundsScreen({
  go,
  toast
}) {
  const {
    Card,
    Badge,
    Button,
    StatReadout
  } = DS;
  const R = window.SMFeatures.rounds;
  const file = R.list[R.list.length - 1].file;
  let live = {};
  try {
    live = JSON.parse(localStorage.getItem("sm-cl-" + file) || "{}");
  } catch (e) {}
  const rounds = R.list.map(r => r.live ? {
    ...r,
    results: Object.fromEntries(R.steps.map(s => [s.id, live[s.id] && live[s.id].state]))
  } : r);
  const [sel, setSel] = React.useState(rounds.length - 1);
  const cur = rounds[sel],
    prev = rounds[sel - 1];
  const count = (r, st) => R.steps.filter(s => r.results[s.id] === st).length;
  const carried = prev ? R.steps.filter(s => prev.results[s.id] === "fail") : [];
  const dot = st => ({
    width: 14,
    height: 14,
    display: "inline-block",
    background: st === "pass" ? "var(--phosphor)" : st === "fail" ? "var(--danger)" : "transparent",
    border: st ? "none" : "2px dashed var(--border-default)",
    boxSizing: "border-box"
  });
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Rounds", R.ticket],
    actions: /*#__PURE__*/React.createElement(Button, {
      size: "sm",
      icon: /*#__PURE__*/React.createElement(Icon, {
        name: "ListChecks"
      }),
      onClick: () => go("checklist")
    }, "Open current round")
  }), /*#__PURE__*/React.createElement("main", {
    style: {
      flex: 1,
      minHeight: 0,
      overflow: "auto",
      padding: 20,
      display: "flex",
      flexDirection: "column",
      gap: 20
    }
  }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("div", {
    style: kitMono
  }, R.ticket, " \xB7 ", rounds.length, " rounds"), /*#__PURE__*/React.createElement("h1", {
    style: {
      margin: "6px 0 0",
      fontFamily: "var(--font-display)",
      fontSize: "var(--display-lg)",
      fontWeight: 400,
      lineHeight: 1,
      textTransform: "uppercase",
      color: "var(--phosphor)"
    }
  }, R.title)), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))",
      gap: 14
    }
  }, rounds.map((r, i) => {
    const p = count(r, "pass"),
      f = count(r, "fail"),
      n = R.steps.length;
    return /*#__PURE__*/React.createElement("button", {
      key: r.n,
      onClick: () => setSel(i),
      style: {
        all: "unset",
        cursor: "pointer",
        border: "2px solid " + (i === sel ? "var(--phosphor)" : "var(--border-default)"),
        padding: "12px 14px",
        display: "flex",
        flexDirection: "column",
        gap: 10
      }
    }, /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        alignItems: "center",
        gap: 8
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-display)",
        fontSize: 26,
        lineHeight: 1,
        color: "var(--phosphor)"
      }
    }, "ROUND ", r.n), r.live && /*#__PURE__*/React.createElement("span", {
      style: {
        marginLeft: "auto"
      }
    }, /*#__PURE__*/React.createElement(Badge, {
      tone: "accent",
      dot: true
    }, "Live"))), /*#__PURE__*/React.createElement("div", {
      style: {
        display: "flex",
        height: 10,
        border: "1px solid var(--border-soft)"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        width: p / n * 100 + "%",
        background: "var(--phosphor)"
      }
    }), /*#__PURE__*/React.createElement("span", {
      style: {
        width: f / n * 100 + "%",
        background: "var(--danger)"
      }
    })), /*#__PURE__*/React.createElement("div", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-muted)"
      }
    }, r.date, " \xB7 ", p, " pass \xB7 ", f, " fail \xB7 ", n - p - f, " unmarked"));
  })), /*#__PURE__*/React.createElement(Card, {
    label: "Step history",
    labelRight: /*#__PURE__*/React.createElement("span", {
      style: {
        display: "flex",
        gap: 10,
        alignItems: "center"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        width: 10,
        height: 10,
        background: "var(--phosphor)"
      }
    }), "pass", /*#__PURE__*/React.createElement("span", {
      style: {
        width: 10,
        height: 10,
        background: "var(--danger)"
      }
    }), "fail", /*#__PURE__*/React.createElement("span", {
      style: {
        width: 10,
        height: 10,
        border: "2px dashed var(--border-default)",
        boxSizing: "border-box"
      }
    }), "not marked"),
    padded: false
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      overflowX: "auto"
    }
  }, /*#__PURE__*/React.createElement("table", {
    style: {
      borderCollapse: "collapse",
      width: "100%",
      fontSize: 13
    }
  }, /*#__PURE__*/React.createElement("thead", null, /*#__PURE__*/React.createElement("tr", null, /*#__PURE__*/React.createElement("th", {
    style: {
      textAlign: "left",
      padding: "8px 14px",
      ...kitMono,
      fontWeight: 500,
      borderBottom: "2px solid var(--border-default)"
    }
  }, "Step"), rounds.map((r, i) => /*#__PURE__*/React.createElement("th", {
    key: r.n,
    style: {
      padding: "8px 10px",
      ...kitMono,
      fontWeight: 500,
      color: i === sel ? "var(--phosphor)" : "var(--text-label)",
      borderBottom: "2px solid var(--border-default)",
      width: 70
    }
  }, r.n)))), /*#__PURE__*/React.createElement("tbody", null, R.steps.map(s => /*#__PURE__*/React.createElement("tr", {
    key: s.id
  }, /*#__PURE__*/React.createElement("td", {
    style: {
      padding: "8px 14px",
      borderBottom: "1px solid var(--border-hair)"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--lavender)",
      marginRight: 10
    }
  }, s.id), s.title), rounds.map((r, i) => /*#__PURE__*/React.createElement("td", {
    key: r.n,
    style: {
      textAlign: "center",
      borderBottom: "1px solid var(--border-hair)",
      background: i === sel ? "var(--surface-hover)" : "transparent"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: dot(r.results[s.id])
  }))))))))), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))",
      gap: 16
    }
  }, /*#__PURE__*/React.createElement(Card, {
    label: "Round " + cur.n,
    titleBlock: {
      left: cur.file,
      right: cur.date
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 12
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      textWrap: "pretty"
    }
  }, cur.note), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 24
    }
  }, /*#__PURE__*/React.createElement(StatReadout, {
    label: "Pass",
    value: count(cur, "pass")
  }), /*#__PURE__*/React.createElement(StatReadout, {
    label: "Fail",
    value: count(cur, "fail"),
    deltaTone: "danger"
  })))), /*#__PURE__*/React.createElement(Card, {
    label: prev ? "Carried over from round " + prev.n : "Carried over"
  }, !carried.length ? /*#__PURE__*/React.createElement("span", {
    style: {
      fontSize: 13,
      color: "var(--text-faint)"
    }
  }, "Nothing failed in the previous round.") : /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      flexDirection: "column",
      gap: 8
    }
  }, carried.map(s => {
    const now = cur.results[s.id];
    return /*#__PURE__*/React.createElement("div", {
      key: s.id,
      style: {
        display: "flex",
        gap: 10,
        alignItems: "center",
        fontSize: 13
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--lavender)",
        width: 24
      }
    }, s.id), /*#__PURE__*/React.createElement("span", {
      style: {
        flex: 1
      }
    }, s.title), /*#__PURE__*/React.createElement(Badge, {
      tone: now === "pass" ? "ok" : now === "fail" ? "danger" : "neutral"
    }, now === "pass" ? "Now passes" : now === "fail" ? "Still fails" : "Not re-run"));
  }))))));
}
function NotesScreen({
  go,
  toast
}) {
  const {
    Badge,
    Button,
    Select
  } = DS;
  const F = window.SMFeatures;
  const [notes, setNotes] = React.useState(() => {
    try {
      return JSON.parse(localStorage.getItem("sm-notes")) || F.notes;
    } catch (e) {
      return F.notes;
    }
  });
  const [proj, setProj] = React.useState("simplex_mind");
  const [draft, setDraft] = React.useState("");
  const save = n => {
    setNotes(n);
    localStorage.setItem("sm-notes", JSON.stringify(n));
  };
  const projects = ["simplex_mind", ...window.SMData.projects.map(p => p.name)];
  const list = notes.filter(n => n.project === proj).sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0));
  const add = () => {
    if (!draft.trim()) return;
    const d = new Date();
    const time = d.toLocaleString("en-US", {
      month: "short",
      day: "numeric"
    }) + " · " + d.toTimeString().slice(0, 5);
    save([{
      id: "n" + Date.now(),
      project: proj,
      text: draft.trim(),
      time,
      pinned: false
    }, ...notes]);
    setDraft("");
  };
  const toIssue = n => {
    window.SMPendingIssue = {
      title: n.text.split(/[.!?]/)[0].slice(0, 80),
      actual: n.text
    };
    save(notes.map(x => x.id === n.id ? {
      ...x,
      promoted: "issue"
    } : x));
    go("review");
  };
  const toMemory = n => {
    save(notes.map(x => x.id === n.id ? {
      ...x,
      promoted: "memory"
    } : x));
    toast("Written to " + proj + " memory");
  };
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(TopBar, {
    crumbs: ["simplex_mind", "Notes", proj],
    actions: null
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      flex: 1,
      minHeight: 0,
      display: "grid",
      gridTemplateColumns: "220px minmax(0,1fr)"
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      borderRight: "1px solid var(--border-soft)",
      overflow: "auto",
      paddingTop: 8
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      padding: "8px 16px"
    }
  }, "Projects"), projects.map(p => {
    const n = notes.filter(x => x.project === p).length;
    return /*#__PURE__*/React.createElement("div", {
      key: p,
      onClick: () => setProj(p),
      style: {
        display: "flex",
        alignItems: "center",
        padding: "8px 16px",
        cursor: "pointer",
        fontSize: 13,
        borderLeft: "3px solid " + (p === proj ? "var(--accent)" : "transparent"),
        background: p === proj ? "var(--surface-hover)" : "transparent",
        color: p === proj ? "var(--text-bright)" : "var(--text-body)"
      }
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        flex: 1
      }
    }, p), /*#__PURE__*/React.createElement("span", {
      style: {
        fontFamily: "var(--font-mono)",
        fontSize: 11,
        color: "var(--text-faint)"
      }
    }, n));
  })), /*#__PURE__*/React.createElement("main", {
    style: {
      overflow: "auto",
      padding: 20,
      display: "flex",
      flexDirection: "column",
      gap: 14,
      maxWidth: 820
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      border: "2px solid var(--border-default)",
      background: "var(--surface-sunken)"
    }
  }, /*#__PURE__*/React.createElement("textarea", {
    value: draft,
    onChange: e => setDraft(e.target.value),
    onKeyDown: e => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) add();
    },
    placeholder: "Jot something about " + proj + "…",
    style: {
      width: "100%",
      boxSizing: "border-box",
      minHeight: 80,
      resize: "vertical",
      padding: "12px 14px",
      background: "transparent",
      border: 0,
      outline: "none",
      fontFamily: "var(--font-mono)",
      fontSize: 13.5,
      lineHeight: 1.5,
      color: "var(--text-body)"
    }
  }), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      alignItems: "center",
      gap: 10,
      padding: "8px 10px",
      borderTop: "1px solid var(--border-soft)"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "\u2318\u21B5 to save"), /*#__PURE__*/React.createElement("span", {
    style: {
      marginLeft: "auto"
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    onClick: add
  }, "Save note")))), list.map(n => /*#__PURE__*/React.createElement("div", {
    key: n.id,
    style: {
      border: "2px solid " + (n.pinned ? "var(--phosphor)" : "var(--border-hair)"),
      padding: "12px 14px",
      display: "flex",
      flexDirection: "column",
      gap: 10
    }
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8,
      alignItems: "center"
    }
  }, /*#__PURE__*/React.createElement("span", {
    style: {
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      color: "var(--text-faint)"
    }
  }, n.time), n.pinned && /*#__PURE__*/React.createElement(Badge, {
    tone: "accent"
  }, "Pinned"), n.promoted && /*#__PURE__*/React.createElement(Badge, {
    tone: "ok",
    dot: true
  }, "\u2192 ", n.promoted), /*#__PURE__*/React.createElement("span", {
    style: {
      marginLeft: "auto",
      display: "flex",
      gap: 4
    }
  }, /*#__PURE__*/React.createElement("button", {
    "aria-label": n.pinned ? "Unpin" : "Pin",
    onClick: () => save(notes.map(x => x.id === n.id ? {
      ...x,
      pinned: !x.pinned
    } : x)),
    style: {
      all: "unset",
      cursor: "pointer",
      color: n.pinned ? "var(--phosphor)" : "var(--text-faint)",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: n.pinned ? "PinOff" : "Pin",
    size: 14
  })), /*#__PURE__*/React.createElement("button", {
    "aria-label": "Delete",
    onClick: () => save(notes.filter(x => x.id !== n.id)),
    style: {
      all: "unset",
      cursor: "pointer",
      color: "var(--text-faint)",
      display: "grid"
    }
  }, /*#__PURE__*/React.createElement(Icon, {
    name: "Trash2",
    size: 14
  })))), /*#__PURE__*/React.createElement("div", {
    style: {
      fontSize: 13.5,
      textWrap: "pretty",
      whiteSpace: "pre-wrap"
    }
  }, n.text), /*#__PURE__*/React.createElement("div", {
    style: {
      display: "flex",
      gap: 8
    }
  }, /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "secondary",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "MessageSquareWarning"
    }),
    onClick: () => toIssue(n)
  }, "Make issue"), /*#__PURE__*/React.createElement(Button, {
    size: "sm",
    variant: "ghost",
    icon: /*#__PURE__*/React.createElement(Icon, {
      name: "Brain"
    }),
    onClick: () => toMemory(n)
  }, "Save to memory")))), !list.length && /*#__PURE__*/React.createElement("div", {
    style: {
      ...kitMono,
      color: "var(--text-faint)"
    }
  }, "No notes for ", proj, " yet"))));
}
Object.assign(window, {
  BoardScreen,
  RoundsScreen,
  NotesScreen,
  boardCols
});
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/WorkspaceScreens.jsx", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/data.js
try { (() => {
window.SMData = {
  projects: [{
    id: "orbit-api",
    name: "orbit-api",
    path: "~/dev/orbit-api",
    branch: "feat/token-refresh",
    status: "warn",
    sessions: 2,
    memory: 41,
    updated: "4 min ago",
    agent: "Claude Code"
  }, {
    id: "ground-ui",
    name: "ground-ui",
    path: "~/dev/ground-ui",
    branch: "main",
    status: "ok",
    sessions: 1,
    memory: 37,
    updated: "22 min ago",
    agent: "Claude Code"
  }, {
    id: "telemetry",
    name: "telemetry-pipe",
    path: "~/dev/telemetry-pipe",
    branch: "fix/backpressure",
    status: "danger",
    sessions: 1,
    memory: 29,
    updated: "1 h ago",
    agent: "Claude Code"
  }, {
    id: "infra",
    name: "infra",
    path: "~/dev/infra",
    branch: "main",
    status: "ok",
    sessions: 0,
    memory: 21,
    updated: "yesterday",
    agent: "—"
  }],
  sessions: [{
    id: "S-0142",
    project: "orbit-api",
    title: "Fix failing auth token tests",
    status: "running",
    started: "14:02",
    tokens: "48.2k",
    tools: 17
  }, {
    id: "S-0141",
    project: "telemetry-pipe",
    title: "Investigate backpressure stall",
    status: "error",
    started: "13:10",
    tokens: "91.6k",
    tools: 42
  }, {
    id: "S-0140",
    project: "ground-ui",
    title: "Refactor pass panel to grid",
    status: "done",
    started: "11:48",
    tokens: "33.0k",
    tools: 12
  }, {
    id: "S-0139",
    project: "orbit-api",
    title: "Add rate-limit middleware",
    status: "done",
    started: "09:15",
    tokens: "27.4k",
    tools: 9
  }],
  transcript: [{
    time: "14:02:11",
    kind: "user",
    text: "Run the failing auth tests and fix them."
  }, {
    time: "14:02:12",
    kind: "tool",
    text: "bash · pnpm test src/auth"
  }, {
    time: "14:02:19",
    kind: "error",
    text: "3 failed, 9 passed · token.spec.ts:42 expected expired=true, got false"
  }, {
    time: "14:02:20",
    kind: "tool",
    text: "read · src/auth/token.ts"
  }, {
    time: "14:02:24",
    kind: "agent",
    text: "isExpired() compares exp (seconds) against Date.now() (milliseconds). Converting exp to ms before the comparison."
  }, {
    time: "14:02:27",
    kind: "tool",
    text: "edit · src/auth/token.ts  +2 −1"
  }, {
    time: "14:02:28",
    kind: "tool",
    text: "bash · pnpm test src/auth"
  }, {
    time: "14:02:35",
    kind: "ok",
    text: "12 passed"
  }, {
    time: "14:02:36",
    kind: "agent",
    text: "All auth tests pass. Saving a memory note: JWT exp is in seconds across this repo."
  }],
  memory: [{
    id: "M-128",
    scope: "orbit-api",
    kind: "convention",
    title: "JWT exp is in seconds",
    body: "All tokens issued by orbit-api store exp as UNIX seconds. Convert to ms before comparing with Date.now().",
    source: "S-0142",
    updated: "14:02",
    tags: ["auth", "jwt"]
  }, {
    id: "M-127",
    scope: "telemetry-pipe",
    kind: "incident",
    title: "Backpressure stall at 4k msg/s",
    body: "Consumer stalls when the ring buffer fills; the producer retry loop never yields. Reproduce with load.sh --rate 4000.",
    source: "S-0141",
    updated: "13:41",
    tags: ["perf", "open"]
  }, {
    id: "M-126",
    scope: "global",
    kind: "preference",
    title: "Use pnpm, never npm",
    body: "All repos use pnpm workspaces. Do not generate package-lock.json.",
    source: "manual",
    updated: "yesterday",
    tags: ["tooling"]
  }, {
    id: "M-125",
    scope: "ground-ui",
    kind: "convention",
    title: "Panels use CSS grid",
    body: "Layout panels are grid-based with named areas. Avoid absolute positioning in pass panels.",
    source: "S-0140",
    updated: "11:59",
    tags: ["ui"]
  }, {
    id: "M-124",
    scope: "infra",
    kind: "fact",
    title: "Staging runs on k3s",
    body: "Staging cluster is k3s on three nodes. kubectl context: stg-k3s.",
    source: "manual",
    updated: "2 days ago",
    tags: ["k8s"]
  }]
};
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/data.js", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/featureData.js
try { (() => {
window.SMFeatures = {
  circleLimit: {
    attempts: 3,
    tokensK: 80
  },
  issueExtras: {
    "I-01": {
      tokens: 22.4,
      repro: ["Open ground-ui at 1280 × 800", "Select any pass in the Passes list", "Look at the pass panel header"],
      console: [{
        time: "14:21:05",
        kind: "warn",
        text: "ResizeObserver loop completed with undelivered notifications."
      }],
      network: [{
        method: "GET",
        url: "/api/passes?window=24h",
        status: 200,
        ms: 182
      }, {
        method: "GET",
        url: "/api/stations",
        status: 200,
        ms: 64
      }],
      history: [{
        session: "S-0140",
        when: "Oct 16 · 11:48",
        summary: "Refactored PassPanel to CSS grid. Header and countdown moved into named areas.",
        files: ["src/panels/PassPanel.tsx", "src/panels/pass-panel.css"],
        tokens: 22.4,
        result: "introduced"
      }]
    },
    "I-02": {
      tokens: 0,
      repro: ["Shrink the window until the elevation chart is under 400px tall", "Read the y-axis labels"],
      console: [],
      network: [{
        method: "GET",
        url: "/api/passes/8812/elevation",
        status: 200,
        ms: 241
      }],
      history: []
    },
    "I-03": {
      status: "fixed",
      tokens: 96.8,
      repro: ["Open Passes tab", "Filter stations to Svalbard and Inuvik", "Switch to Telemetry, then back to Passes"],
      console: [{
        time: "14:31:02",
        kind: "error",
        text: "Warning: Cannot update a component (StationFilter) while rendering a different component (Tabs)."
      }, {
        time: "14:31:02",
        kind: "tool",
        text: "store: filters/reset dispatched by Tabs.onChange"
      }],
      network: [{
        method: "GET",
        url: "/api/passes?stations=all",
        status: 200,
        ms: 203
      }, {
        method: "PUT",
        url: "/api/prefs/filters",
        status: 409,
        ms: 88
      }],
      history: [{
        session: "S-0141",
        when: "Oct 16 · 13:10",
        summary: "Moved filter into a context provider. Filter still reset on tab change.",
        files: ["src/filters/StationFilter.tsx"],
        tokens: 31.2,
        result: "still broken"
      }, {
        session: "S-0142",
        when: "Oct 16 · 13:52",
        summary: "Memoised Tabs children. No change to reset behaviour.",
        files: ["src/layout/Tabs.tsx"],
        tokens: 28.0,
        result: "still broken"
      }, {
        session: "S-0143",
        when: "Oct 16 · 14:36",
        summary: "Moved station filter into the global store; Tabs no longer dispatches filters/reset.",
        files: ["src/store/filters.ts", "src/layout/Tabs.tsx", "src/filters/StationFilter.tsx"],
        tokens: 37.6,
        result: "fixed"
      }],
      verify: {
        after: "c8"
      }
    },
    "I-04": {
      tokens: 6.1,
      repro: ["Open any card with a title block", "Check the revision line contrast"],
      console: [],
      network: [],
      history: [{
        session: "S-0141",
        when: "Oct 16 · 13:10",
        summary: "Revision line now uses --ink-2 on ink surfaces (5.1:1).",
        files: ["src/theme/titleblock.css"],
        tokens: 6.1,
        result: "fixed"
      }],
      verify: {
        after: "c9"
      }
    }
  },
  afterCaptures: [{
    id: "c8",
    name: "Screenshot 2026-10-16 at 14.52.18.png",
    w: 1440,
    h: 900,
    time: "14:52",
    issue: "I-03",
    after: true
  }, {
    id: "c9",
    name: "Screenshot 2026-10-16 at 14.54.40.png",
    w: 1440,
    h: 900,
    time: "14:54",
    issue: "I-04",
    after: true
  }],
  templates: [{
    id: "fix",
    name: "Fix this issue",
    intro: "Fix the issue below. Keep the change as small as possible, run the tests that cover it, and tell me which files you changed.",
    outro: "When done, mark the issue fixed and write a one-line memory note if you learned something about this repo."
  }, {
    id: "investigate",
    name: "Investigate only",
    intro: "Investigate the issue below. Do not change any files. Report the root cause, the files involved, and a proposed fix.",
    outro: "Stop after the report."
  }, {
    id: "checklist",
    name: "Write a re-test checklist",
    intro: "Write a manual test checklist for the fix to the issue below, in the usual NN-YYYY-MM-DD_<slug>-manual-tests.md format.",
    outro: "Steps must be runnable in under 5 minutes. Each step needs Pass and Fail lines."
  }, {
    id: "explain",
    name: "Explain the diff",
    intro: "Explain what the last change for this issue did and why, in plain terms, for a reviewer who has not read the code.",
    outro: ""
  }],
  rounds: {
    ticket: "SIMP-D1-087",
    title: "Live statusline matches the repo copy",
    list: [{
      n: "01",
      date: "2026-10-06",
      file: "01-2026-10-06_statusline-live-copy-manual-tests_reviewed.md",
      note: "First pass on the old live copy.",
      results: {
        P1: "pass",
        P2: "pass",
        S1: "fail",
        S2: "fail",
        S3: "pass"
      }
    }, {
      n: "02",
      date: "2026-10-08",
      file: "02-2026-10-08_statusline-live-copy-manual-tests_reviewed.md",
      note: "Backup step added; live copy still differs.",
      results: {
        P1: "pass",
        P2: "pass",
        S1: "fail",
        S2: "pass",
        S3: "pass"
      }
    }, {
      n: "03",
      date: "2026-10-10",
      file: "03-2026-10-10_statusline-live-copy-manual-tests_reviewed.md",
      note: "Install attempted from the wrong branch.",
      results: {
        P1: "pass",
        P2: "fail",
        S1: "fail",
        S2: "pass",
        S3: "fail"
      }
    }, {
      n: "04",
      date: "2026-10-13",
      file: "04-2026-10-13_statusline-live-copy-manual-tests.md",
      note: "Current round. Results come from your marks in the Checklist tab.",
      live: true,
      results: {}
    }],
    steps: [{
      id: "P1",
      title: "A terminal in the repo"
    }, {
      id: "P2",
      title: "Branch is develop"
    }, {
      id: "S1",
      title: "Live copy is byte for byte the repo copy"
    }, {
      id: "S2",
      title: "The old copy is kept"
    }, {
      id: "S3",
      title: "Statusline works in Claude Code"
    }]
  },
  tickets: [{
    id: "I-01",
    ticket: "SIMP-G2-031",
    project: "ground-ui",
    title: "Pass panel clips countdown at 1280px",
    severity: "major",
    status: "open",
    tokens: 22.4,
    attempts: 1,
    captures: 1,
    review: "R-018"
  }, {
    id: "I-02",
    ticket: "SIMP-G2-032",
    project: "ground-ui",
    title: "Elevation chart y-axis labels overlap",
    severity: "minor",
    status: "open",
    tokens: 0,
    attempts: 0,
    captures: 1,
    review: "R-018"
  }, {
    id: "I-03",
    ticket: "SIMP-G2-029",
    project: "ground-ui",
    title: "Station filter resets on tab switch",
    severity: "blocker",
    status: "fixed",
    tokens: 96.8,
    attempts: 3,
    captures: 2,
    review: "R-018"
  }, {
    id: "I-04",
    ticket: "SIMP-G2-030",
    project: "ground-ui",
    title: "Title block text below contrast on ink",
    severity: "polish",
    status: "fixed",
    tokens: 6.1,
    attempts: 1,
    captures: 2,
    review: "R-018"
  }, {
    id: "T-11",
    ticket: "SIMP-D1-087",
    project: "simplex_mind",
    title: "Live statusline matches the repo copy",
    severity: "major",
    status: "sent",
    tokens: 41.0,
    attempts: 4,
    captures: 0,
    review: "Round 04"
  }, {
    id: "T-12",
    ticket: "SIMP-L3-015",
    project: "simplex_mind",
    title: "Keychain login for macOS statusline",
    severity: "minor",
    status: "verified",
    tokens: 18.3,
    attempts: 1,
    captures: 0,
    review: "Round 02"
  }, {
    id: "T-13",
    ticket: "SIMP-D2-157",
    project: "simplex_mind",
    title: "Count considerations apart from active tickets",
    severity: "minor",
    status: "verified",
    tokens: 24.9,
    attempts: 2,
    captures: 0,
    review: "Round 03"
  }, {
    id: "T-14",
    ticket: "SIMP-O1-204",
    project: "orbit-api",
    title: "JWT expiry compared in wrong unit",
    severity: "blocker",
    status: "verified",
    tokens: 48.2,
    attempts: 1,
    captures: 1,
    review: "S-0142"
  }, {
    id: "T-15",
    ticket: "SIMP-T1-310",
    project: "telemetry-pipe",
    title: "Backpressure stall at 4k msg/s",
    severity: "blocker",
    status: "sent",
    tokens: 91.6,
    attempts: 3,
    captures: 3,
    review: "S-0141"
  }, {
    id: "T-16",
    ticket: "SIMP-O1-207",
    project: "orbit-api",
    title: "Rate-limit headers missing on 429",
    severity: "minor",
    status: "open",
    tokens: 0,
    attempts: 0,
    captures: 1,
    review: "—"
  }],
  notes: [{
    id: "n1",
    project: "simplex_mind",
    text: "statusline: considerations count only shows when a ticket DB has an open consideration. Need a fixture DB to see it.",
    time: "Oct 13 · 16:20",
    pinned: true
  }, {
    id: "n2",
    project: "simplex_mind",
    text: "Old live copy backup lives in ~/.simplex-work/SIMP-D1-087/",
    time: "Oct 13 · 16:02",
    pinned: false
  }, {
    id: "n3",
    project: "ground-ui",
    text: "Filter state lives in the tab component, not the store. Ask Claude to move it before next review.",
    time: "Oct 14 · 10:15",
    pinned: true
  }, {
    id: "n4",
    project: "ground-ui",
    text: "Countdown wraps at 1280 but not 1440. Check the header min-width.",
    time: "Oct 16 · 14:22",
    pinned: false
  }, {
    id: "n5",
    project: "telemetry-pipe",
    text: "load.sh --rate 4000 reproduces the stall in about 40 seconds.",
    time: "Oct 16 · 13:41",
    pinned: false
  }],
  memoryReview: {
    "M-128": false,
    "M-127": false,
    "M-125": true
  }
};
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/featureData.js", error: String((e && e.message) || e) }); }

// ui_kits/dashboard/reviewData.js
try { (() => {
window.SMReview = {
  review: {
    id: "R-018",
    title: "Pass panel refactor review",
    project: "ground-ui",
    branch: "feat/pass-panel",
    commit: "a41c9e2",
    session: "S-0140"
  },
  issues: [{
    id: "I-01",
    title: "Pass panel clips countdown at 1280px",
    severity: "major",
    area: "Pass panel",
    status: "open",
    expected: "Countdown stays on the same row as the pass name at every width from 1024px up.",
    actual: "At 1280px the header takes the full row, the countdown wraps underneath and is clipped by the panel edge.",
    capture: "c1",
    pins: [{
      x: 74,
      y: 16,
      note: "Countdown clipped by panel edge"
    }, {
      x: 28,
      y: 16,
      note: "Header spans the full row"
    }],
    docs: ["d1", "d4"],
    sent: null
  }, {
    id: "I-02",
    title: "Elevation chart y-axis labels overlap",
    severity: "minor",
    area: "Charts",
    status: "open",
    expected: "Axis labels every 15°, no overlap.",
    actual: "10° and 15° labels render on top of each other below 400px chart height.",
    capture: "c2",
    pins: [{
      x: 9,
      y: 62,
      note: "10° / 15° overlap"
    }],
    docs: ["d2"],
    sent: null
  }, {
    id: "I-03",
    title: "Station filter resets on tab switch",
    severity: "blocker",
    area: "Filters",
    status: "sent",
    expected: "Selected stations persist when switching between Passes and Telemetry tabs.",
    actual: "Filter clears to All stations every time the tab changes.",
    capture: "c3",
    pins: [{
      x: 18,
      y: 9,
      note: "Was 'Svalbard, Inuvik' before switching"
    }],
    docs: [],
    sent: "S-0143"
  }, {
    id: "I-04",
    title: "Title block text below contrast on ink",
    severity: "polish",
    area: "Theme",
    status: "fixed",
    expected: "Muted text on ink surfaces at 4.5:1 or better.",
    actual: "Revision line uses --ink-3 on --ink-1.",
    capture: "c4",
    pins: [],
    docs: [],
    sent: "S-0141"
  }],
  checklistFile: "checklists/04-2026-10-13_statusline-live-copy-manual-tests.md",
  captures: [{
    id: "c1",
    name: "Screenshot 2026-10-16 at 14.21.07.png",
    w: 1280,
    h: 800,
    time: "14:21",
    issue: "I-01"
  }, {
    id: "c2",
    name: "Screenshot 2026-10-16 at 14.24.52.png",
    w: 1440,
    h: 900,
    time: "14:24",
    issue: "I-02"
  }, {
    id: "c3",
    name: "Screenshot 2026-10-16 at 14.31.10.png",
    w: 1440,
    h: 900,
    time: "14:31",
    issue: "I-03"
  }, {
    id: "c4",
    name: "Screenshot 2026-10-16 at 14.33.45.png",
    w: 1440,
    h: 900,
    time: "14:33",
    issue: "I-04"
  }, {
    id: "c5",
    name: "Screenshot 2026-10-16 at 14.40.02.png",
    w: 1024,
    h: 768,
    time: "14:40",
    issue: null
  }, {
    id: "c6",
    name: "Screenshot 2026-10-16 at 14.41.19.png",
    w: 1440,
    h: 900,
    time: "14:41",
    issue: null
  }, {
    id: "c7",
    name: "Screenshot 2026-10-16 at 14.44.36.png",
    w: 1920,
    h: 1080,
    time: "14:44",
    issue: null
  }],
  docs: [{
    id: "d1",
    group: "Specs",
    title: "Pass panel layout",
    path: "docs/specs/pass-panel.md",
    updated: "Oct 14",
    blocks: [{
      h: "Layout"
    }, {
      p: "The pass panel is a three-row grid: header, timeline, detail. The header row holds the pass name on the left and the countdown on the right; both stay on one row from 1024px up."
    }, {
      h: "Breakpoints"
    }, {
      li: ["≥ 1440px: detail beside timeline", "1024–1439px: detail below timeline", "< 1024px: panel goes full width"]
    }]
  }, {
    id: "d2",
    group: "Specs",
    title: "Elevation chart",
    path: "docs/specs/elevation-chart.md",
    updated: "Oct 9",
    blocks: [{
      p: "Y axis 0–90°, labels every 15°. Minimum chart height 320px; below that, drop to 30° steps."
    }]
  }, {
    id: "d3",
    group: "Notes",
    title: "Review notes — Oct 14",
    path: "notes/2026-10-14-review.md",
    updated: "Oct 14",
    blocks: [{
      li: ["Filter state lives in the tab component, not the store", "Ask Claude to move filter to store before next review", "Check countdown again after grid refactor"]
    }]
  }, {
    id: "d4",
    group: "Records",
    title: "ADR-007: Panels use CSS grid",
    path: "docs/decisions/ADR-007-grid-panels.md",
    updated: "Oct 2",
    blocks: [{
      h: "Decision"
    }, {
      p: "All layout panels use CSS grid with named areas. Absolute positioning is not used inside panels."
    }, {
      h: "Status"
    }, {
      p: "Accepted."
    }]
  }, {
    id: "d5",
    group: "Records",
    title: "Changelog",
    path: "CHANGELOG.md",
    updated: "Oct 15",
    blocks: [{
      h: "0.9.0"
    }, {
      li: ["Pass panel moved to grid layout", "Station filter added", "Ink title blocks"]
    }]
  }, {
    id: "d6",
    group: "Session logs",
    title: "S-0140 summary",
    path: ".simplex/sessions/S-0140.md",
    updated: "Today",
    blocks: [{
      p: "Refactored PassPanel.tsx to CSS grid. Removed absolute positioning from header and countdown. 6 files changed, tests pass."
    }]
  }]
};
})(); } catch (e) { __ds_ns.__errors.push({ path: "ui_kits/dashboard/reviewData.js", error: String((e && e.message) || e) }); }

__ds_ns.LogStream = __ds_scope.LogStream;

__ds_ns.SideNav = __ds_scope.SideNav;

__ds_ns.Badge = __ds_scope.Badge;

__ds_ns.Button = __ds_scope.Button;

__ds_ns.Card = __ds_scope.Card;

__ds_ns.IconButton = __ds_scope.IconButton;

__ds_ns.Pictogram = __ds_scope.Pictogram;

__ds_ns.Tag = __ds_scope.Tag;

__ds_ns.Meter = __ds_scope.Meter;

__ds_ns.SpecTable = __ds_scope.SpecTable;

__ds_ns.StatReadout = __ds_scope.StatReadout;

__ds_ns.Dialog = __ds_scope.Dialog;

__ds_ns.Toast = __ds_scope.Toast;

__ds_ns.Tooltip = __ds_scope.Tooltip;

__ds_ns.Checkbox = __ds_scope.Checkbox;

__ds_ns.Input = __ds_scope.Input;

__ds_ns.Radio = __ds_scope.Radio;

__ds_ns.Select = __ds_scope.Select;

__ds_ns.Switch = __ds_scope.Switch;

__ds_ns.DimLabel = __ds_scope.DimLabel;

__ds_ns.IsoRack = __ds_scope.IsoRack;

__ds_ns.IsoUnit = __ds_scope.IsoUnit;

__ds_ns.Tabs = __ds_scope.Tabs;

})();
