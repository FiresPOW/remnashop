const files = import.meta.glob<string>("./logos/*.{png,svg}", { eager: true, import: "default" });

// keyed by gateway type: ./logos/YOOKASSA.png -> YOOKASSA
export const GATEWAY_LOGOS: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(files).map(([path, url]) => [path.slice("./logos/".length).replace(/\.\w+$/, ""), url]),
);

const methodFiles = import.meta.glob<string>("./method-logos/*.{png,svg}", { eager: true, import: "default" });

// a payment method's own mark (./method-logos/SBP.svg -> SBP); a method without one shows its gateway's
export const METHOD_LOGOS: Readonly<Record<string, string>> = {
  YOO_MONEY: GATEWAY_LOGOS.YOOMONEY,
  ...Object.fromEntries(
    Object.entries(methodFiles).map(([path, url]) => [path.slice("./method-logos/".length).replace(/\.\w+$/, ""), url]),
  ),
};
