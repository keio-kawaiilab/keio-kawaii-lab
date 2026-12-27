// IDs from the rail-preview release. Keep held and unreviewed venues out of deep links.
const supported = new Set(`aeonmall-hakusan-parking-event aichi-prefectural-art-theater animate-hall-black ariake-arena asahikawa-civic-cultural-hall atsugi-culture-hall axes-sapporo bellesalle-shibuya-garden
bellesalle-shiodome culttz-kawasaki duo-music-exchange emiterrace-tokorozawa-e-cube fenice-sacay fukuoka-sunpalace fukushima-azuma-park-special ginowan-open-air
grand-cube-osaka gunma-music-center hakodate-civic-hall happiness-arena hiroshima-green-arena hiroshima-hbg-hall hondanomori-hokuden-hall htb-water-garden
hulic-hall-tokyo ig-arena iichiko-gran-theater jp-00904b78cb jp-012587b917 jp-01ff5a5c3e jp-0230e86322 jp-0362d5aee9
jp-041b50b345 jp-04cdfa4ea1 jp-056e6c2226 jp-05d986b27d jp-060befa036 jp-06ffda2048 jp-079d4df8dd jp-083068ab00
jp-093714a24a jp-0951febcd6 jp-09ce2dde0e jp-0a151c6117 jp-0a184015fa jp-0a5523b981 jp-0a8ff8b335 jp-0bd1e848c5
jp-0c8a58475c jp-0ef6c20dc9 jp-1037ec4842 jp-121a9bb60f jp-13ca641e9b jp-14d2c6f560 jp-171489ba19 jp-1756b39226
jp-17a7bbc2b6 jp-18d834ec40 jp-19027bcf72 jp-19034f8aa5 jp-19596c4464 jp-1b2229d1a6 jp-1b5e6db43b jp-1d31f0040a
jp-1d8a9d89cb jp-1dbe8b868b jp-1e81941012 jp-1f34f95910 jp-1f5df0773e jp-20394b0a2c jp-2094ec349a jp-209ed2b658
jp-20d199fec0 jp-2139bea0fa jp-2183278413 jp-21bb086ce4 jp-224059eb91 jp-22560d55b6 jp-2284a74eba jp-235e258415
jp-24664f8a6f jp-25c7891e64 jp-25f823fbb2 jp-26192ac269 jp-2635ebf58f jp-2664a5f652 jp-270d3e81af jp-27b304bde6
jp-287bb86e33 jp-289ad9b140 jp-2a30a7622b jp-2abf0718cb jp-2ada873c78 jp-2d6b6a4c10 jp-2da59b48f2 jp-2de5f89882
jp-31a775a324 jp-31c1ce115a jp-329d5d2740 jp-32d6335f19 jp-32e0c83ae9 jp-344b919c73 jp-3579f67211 jp-3629f1bd21
jp-3681e3494e jp-379278ea45 jp-3af356dd02 jp-3b22fac71f jp-3b84bc0724 jp-3c900ba83a jp-3d11aabb8e jp-3ee645387b
jp-3f0fa17df8 jp-3f32b77b67 jp-3f33ab122a jp-3f6dd10cc0 jp-40691bd1a4 jp-40dae54bc6 jp-42013a104b jp-437cd18a1e
jp-44a07a9863 jp-44c5e9a3e1 jp-46bf90411e jp-476df72c75 jp-48ad37d446 jp-49253e0ca6 jp-492f1954ea jp-49bff80115
jp-4b46a2eddb jp-4c33ce9ddf jp-4c849f7ba8 jp-4ce15dee8c jp-4cf803cc4e jp-4d267f7af9 jp-4d37698225 jp-4dac15254c
jp-4dcd3fbf7b jp-4e5e23d807 jp-4fa519777a jp-5045ab3402 jp-504f15362a jp-5070736ce9 jp-50b9be911e jp-516495d9d6
jp-51ebee3c57 jp-51f20cc1c0 jp-53ac92dcdd jp-5493699f9a jp-55070561c7 jp-55b1b561ba jp-575c29a885 jp-58d53f1cff
jp-5ac2f74854 jp-5e1a527ca2 jp-5ee7a13836 jp-5eea2c1b18 jp-5f3dc5e365 jp-5fdf989336 jp-6107775507 jp-623c42f3d5
jp-628574f603 jp-63045f534f jp-63056c62ea jp-634ef42184 jp-635c824e6b jp-6536c6609e jp-66026c3a19 jp-669a4a21c3
jp-66ac83f9ff jp-66e5a4a42e jp-67361a3fb5 jp-681f5d260b jp-682f6f904b jp-6894e037c5 jp-68c0242b92 jp-694a8efa9c
jp-699377208a jp-6a5405d0fa jp-6ab744a5f4 jp-6b0d37d394 jp-6ba7182a78 jp-6bd34c4e49 jp-6e9717e29f jp-6eb93e582e
jp-6efafd17db jp-6f37ae7d38 jp-726523b16d jp-72c2cec81f jp-73cc490bf1 jp-744270cbd8 jp-74766a7437 jp-75047e7af4
jp-7585dda49d jp-7591b20116 jp-75d6bbbc05 jp-76561cdbea jp-795fd8094a jp-7b0ba0fbfb jp-7b4f5efe34 jp-7b8c117b94
jp-7b9d0cf454 jp-7bf5c680af jp-7ce6e7941f jp-7cec97bf6b jp-7ddda3961b jp-7e05c450b8 jp-7e89649b9c jp-81b317c2c4
jp-82a6a4470f jp-82b02305be jp-82bd52b217 jp-834ab33d90 jp-843052c8a8 jp-846fe80776 jp-84dfc8fba3 jp-871352ae1f
jp-8813eef825 jp-899f2c5c35 jp-8a69741613 jp-8b39d54504 jp-8c8b705eaa jp-8ccb2d5319 jp-8e7156f0b3 jp-8eacce1c40
jp-8f32c387d9 jp-8f7b798e1f jp-909e70568a jp-9117a05bf4 jp-9160f65158 jp-91bc62bf16 jp-94142a3cb5 jp-9419426f6f
jp-9471244d6e jp-958c3c5297 jp-959613f427 jp-95ce782fa0 jp-96bde4e6f4 jp-973f156254 jp-97bb83723d jp-98e297322d
jp-996ddf3806 jp-9989d04ed8 jp-9a75ed2789 jp-9b05cb374c jp-9b64173663 jp-9b8fa38f22 jp-9dff8c0a7d jp-9e22a6ea7b
jp-9eab102f8d jp-a072679d1c jp-a0cd158472 jp-a16ffa2456 jp-a17651b366 jp-a179a16378 jp-a17c65b2a5 jp-a35671ec5a
jp-a40048ac38 jp-a5a39c1d28 jp-a68c79d1c7 jp-a70274271e jp-a7231469c4 jp-a81ccb7e34 jp-a926630a70 jp-a95d9d64a4
jp-a95dbe0de0 jp-a969b05eb3 jp-a9c8c9558e jp-aaea24fc68 jp-ab99fcca75 jp-acd67bca18 jp-ad2377b978 jp-ae22f8fb8f
jp-af94c95fff jp-afd8e95d1a jp-b0bce60d6c jp-b259d38511 jp-b3db7e9469 jp-b595c8d4bf jp-b734a1e27b jp-b7a077bb31
jp-b84eccaebd jp-bc64c64b1f jp-bc6ffeee62 jp-bd08b534bf jp-bda45a1320 jp-bea285a5fa jp-bf1756d641 jp-bf1fd5955a
jp-bf69dff4e5 jp-bfac5666fd jp-c06bcaaab6 jp-c1eb44322d jp-c2d6bef4b6 jp-c3bcedfe6c jp-c47147f3a7 jp-c57b558834
jp-c5b57a2ba8 jp-c75671b171 jp-c83f5b4985 jp-c919ab83ee jp-c933b54e29 jp-ca10084af5 jp-ca17f5319c jp-cb7a437e7f
jp-cb823df254 jp-cce2e46b69 jp-cd18395291 jp-cd37798325 jp-cd778f4e9c jp-cdbdb26100 jp-ce953d5dc2 jp-cf098cce0b
jp-cf7bcf5c45 jp-d002a58c93 jp-d4a02c2815 jp-d518fd4f02 jp-d562d14f37 jp-d64527586a jp-d6a043c811 jp-d7dae53381
jp-d96626c520 jp-d96badee39 jp-d96bf4b592 jp-d9de75ada2 jp-dbd8313b35 jp-dc1bb19542 jp-dc9a6779d7 jp-dd654cad26
jp-dda934eb84 jp-dee5b6fba3 jp-df2908a671 jp-df6afd859e jp-dfe455764f jp-e0a8f3062c jp-e13b6def41 jp-e211adc392
jp-e22a2ad55f jp-e3d0d903b6 jp-e413683f22 jp-e42aa89ab0 jp-e49c139960 jp-e57adda973 jp-e5d2272b09 jp-e801882eaf
jp-e8880dd77b jp-e929c38b4c jp-e937ff60cb jp-e9949b729b jp-ea29046ae7 jp-eb833347f0 jp-eb9ebbfe87 jp-ec4510b30c
jp-ed76bd7327 jp-edb157ecc9 jp-ef058fa4f5 jp-f0597f6256 jp-f0c207b386 jp-f115c63c09 jp-f1292b88c8 jp-f222c23076
jp-f30de715e0 jp-f3961b7127 jp-f4010da753 jp-f6eb149297 jp-f903c1b271 jp-fa3d53b278 jp-fb47cc7769 jp-fb4ac11568
jp-fb60093ab9 jp-fc40bddfe7 jp-fd7a738cf7 jp-fdb0b9e41c jp-fe946a3e1d jp-feb181690f jp-feba408e3c jp-ffc1bb67a2
k-arena-yokohama kanazawa-kagekiza kitakyushu-messe kobe-world-hall kochi-prefectural-hall kt-zepp-yokohama kumamoto-jo-hall laketown-kaze-hikari
lalaport-anjo-saison lalaport-tachikawa-tachihi-event-plaza lalaport-toyosu-seaside-deck line-cube-shibuya makuhari-messe-event-hall marine-messe-fukuoka-a marine-messe-fukuoka-b matsuyama-civic-hall
mie-prefectural-cultural-center miyagi-sekisui-heim-super-arena miyako-coastal-resort-hirara-turiver morino-hall-21 nagaragawa-convention-center nagashima-spa-dome new-national-playhouse niigata-prefectural-hall
nippon-budokan niterra-forest-hall noevir-stadium-kobe odaiba-wangan okinawa-convention-theater omiya-sonic-city pacifico-yokohama-exhibition-d pia-arena-mm
rexam-hall saitama-stadium-outdoor-special sapporo-factory-atrium sapporo-hitaru sendai-sunplaza-hall sevenpark-amami-stadium sgc-hall-ariake shimizu-marine-park
shinjuku-sumitomo-sankaku-hiroba spotify-o-east spotify-o-west terrace-mall-matsudo-komorebi toda-culture-hall tokorozawa-sakuratown-sennin-terrace tokyo-garden-theater tokyo-ryutsu-center-f-hall
tower-records-shibuya-rooftop toyosu-pit toyosuna-park toyota-arena-tokyo usj-gramercy utsunomiya-cultural-hall waseda-arena west-japan-general-exhibition-center
ykk-ap-arena yokohama-arena yokosuka-arts-theatre yonago-convention-center yoyogi-first-gymnasium zepp-divercity-tokyo zepp-haneda zepp-namba-osaka`.split(/\s+/));

export function routeLink(venue, label, className) {
  if (!venue || venue.archive || !supported.has(venue.id)) return null;
  const link = document.createElement("a");
  link.href = "rail-preview/?venue=" + encodeURIComponent(venue.id);
  link.className = className;
  link.textContent = label;
  link.setAttribute("aria-label", venue.name + "までの乗換案内");
  return link;
}

function key(name) {
  return name.normalize("NFKC").trim()
    .replace(/^(北海道|東京都|京都府|大阪府|.{2,3}県)\s+/, "")
    .replace(/\(〒[^)]*\)/g, "")
    .replace(/[\s・･'’]/g, "").replace(/[〜～~]/g, "~").replace(/[‐‑–—−]/g, "-")
    .toLowerCase();
}

export function addScheduleRoutes(cards, venues) {
  const lookup = new Map();
  for (const venue of venues) {
    for (const name of [venue.name, ...(venue.aliases || [])]) {
      const k = key(name);
      if (!k) continue;
      // Never resolve ambiguous aliases by catalog order.
      lookup.set(k, lookup.has(k) && lookup.get(k) !== venue ? null : venue);
    }
  }
  const style = document.createElement("style");
  style.textContent = ".venue-rail-link{display:inline-flex;align-items:center;min-height:32px;margin-inline-start:.65em;white-space:nowrap;font-size:12px;font-weight:700;color:var(--navy);text-underline-offset:3px}.venue-rail-link::before{content:attr(data-label)}";
  document.head.append(style);
  function attach(anchor) {
    if (anchor.nextElementSibling?.classList.contains("venue-rail-link")) return;
    const name = new URL(anchor.href).searchParams.get("name");
    if (!name) return;
    const route = routeLink(lookup.get(key(name)), "乗換案内", "venue-rail-link");
    if (!route) return;
    // Saved events and venue info read the row's textContent as the place name.
    route.dataset.label = route.textContent;
    route.textContent = "";
    anchor.after(route);
  }
  const selector = 'a.venue-link[href*="venue.html?"]';
  function enhance(node) {
    if (node.nodeType !== 1) return;
    if (node.matches(selector)) attach(node);
    else node.querySelectorAll(selector).forEach(attach);
  }
  enhance(cards);
  new MutationObserver(records => {
    for (const record of records) record.addedNodes.forEach(enhance);
  }).observe(cards, {childList:true, subtree:true});
}
