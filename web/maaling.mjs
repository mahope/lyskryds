// Besøgstælling på alle byggede sider. Vasken i public/maaling.js er synkron og ligger
// først; trackeren er async, så en langsom statistikserver ikke holder kortet tilbage.
export function maaling() {
  return {
    name: "lyskryds-maaling",
    apply: "build",
    transformIndexHtml: () => [
      { tag: "script", attrs: { src: "/maaling.js" }, injectTo: "head" },
      { tag: "script", injectTo: "head", attrs: {
        async: true,
        src: "https://stats.mahoje.dk/s.js",
        "data-domains": "lyskryds.mahoje.dk",
        "data-before-send": "umamiBeforeSend",
      } },
    ],
  };
}
