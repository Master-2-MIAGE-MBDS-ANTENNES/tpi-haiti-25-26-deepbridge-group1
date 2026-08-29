/** @type {import('next').NextConfig} */
const nextConfig = {
  webpack: (config, { isServer }) => {
    // Les décodeurs WebAssembly de @cornerstonejs/dicom-image-loader sont compilés par
    // Emscripten : leur glue JavaScript teste la présence de `fs` et `path` pour savoir
    // si elle tourne sous Node. Ces branches sont mortes dans un navigateur, mais
    // webpack tente quand même de les résoudre et échoue.
    config.resolve.fallback = { ...config.resolve.fallback, fs: false, path: false, crypto: false };

    // Les `.wasm` de ces paquets sont chargés par leur propre glue Emscripten, qui les
    // récupère par URL. Webpack ne doit donc PAS les analyser comme des modules
    // WebAssembly : il buterait sur leurs imports Emscripten (`Can't resolve 'a'`,
    // levé par @icr/polyseg-wasm). On les traite en simples ressources.
    config.module.rules.push({ test: /\.wasm$/, type: "asset/resource" });

    // Rien de tout cela n'a de sens dans le rendu serveur : le viewer est importé en
    // `dynamic(..., {ssr:false})`, on ne fait qu'éviter que le bundle serveur le tire.
    if (isServer) {
      config.externals = [...(config.externals ?? []), "@cornerstonejs/dicom-image-loader"];
    }
    return config;
  },
};

export default nextConfig;
