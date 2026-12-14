/* 平台配置：推送到 GitHub 后按需修改这里，无需改其他代码。 */
window.PLATFORM_CONFIG = {
  // 免费表单服务地址（Formspree / Formspark / Getform 等）。
  // 留空时，人工添加只保存浏览器本地草稿，不会发送到线上。
  // 申请后把形如 https://formspree.io/f/xxxxxx 的地址填进来即可。
  formEndpoint: "",

  // 数据源文件（相对路径）
  dataUrl: "data/models.json",

  // 自动采集脚本抓取的来源（供 scripts/collect.py 与说明使用）
  collectSources: [
    "https://www.nongjitong.com/",
    "https://www.nongji360.com/",
    "https://td.sxwhkj.com/",
    "https://www.came.net.cn/"
  ]
};
