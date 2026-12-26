const path = require("path")
const rspack = require("@rspack/core")
const WorkboxPlugin = require("@aaroon/workbox-rspack-plugin")

const settings = window.settings // Replaced by django-npm-mjs
const transpile = window.transpile // Replaced by django-npm-mjs

const predefinedVariables = {
    transpile_VERSION: transpile.VERSION
}

// Workbox precaching must only fetch the app shell needed to start and edit
// offline. Large WASM binaries, source maps, document fonts, every-locale
// translation JSONs and admin/print bundles are fetched on demand over HTTP
// (where hashed URLs are cached for a year). Precaching them made `install`
// download 150+ MB across 700+ requests and fail/loop on slower links.
function isPrecacheableUrl(rawUrl) {
    const clean = String(rawUrl).split("?")[0]
    if (
        clean.endsWith(".map") ||
        clean.endsWith(".wasm") ||
        clean.endsWith(".gz") ||
        clean.endsWith(".zip") ||
        clean.endsWith(".icc")
    ) {
        return false
    }
    if (
        clean.includes("/lingotweaker-packs/") ||
        clean.includes("/paged/") ||
        clean.includes("/fonts/") ||
        clean.includes("/locale/") ||
        clean.includes("fontawesome/webfonts/") ||
        clean.includes("/admin/")
    ) {
        return false
    }
    if (/\.(woff2?|ttf|eot|svg)$/.test(clean) && !clean.endsWith("icon.svg")) {
        return false
    }
    const nonShellBundles = [
        "admin_console",
        "maintenance",
        "test_caret",
        "schema_export",
        "document_admin",
        "document_template_admin",
        "document_template_list_admin"
    ]
    return !nonShellBundles.some(
        name => clean.endsWith(`/${name}.js`) || clean.includes(`/${name}.`)
    )
}

module.exports = {
    mode: settings.DEBUG ? "development" : "production",
    devtool: settings.SOURCE_MAPS || false,
    // The bundle runs in the browser: `__dirname`/`__filename` must be
    // undefined (not the mock rspack would otherwise inject). This also
    // prevents Emscripten-style Node branches (e.g. fonteditor-core's WOFF2
    // decoder) from ever being taken, and silences the associated mock
    // warnings.
    node: {
        __dirname: false,
        __filename: false
    },
    externals: [
        ({request}, callback) => {
            if (request && request.startsWith("node:")) {
                // Leave Node.js built-ins external. They only appear in
                // Node-only code paths guarded by process.versions.node, so
                // this bundle never loads them in the browser.
                return callback(null, "commonjs " + request)
            }
            if (request === "@resvg/resvg-js") {
                // Node-only optional dependency of @fiduswriter/document,
                // reached via a dynamic import() guarded by
                // `typeof document === "undefined"` (svg2png uses the DOM
                // canvas in browsers). Bundling it would drag a native .node
                // binding and bare require("fs")/require("path") into the
                // browser bundle, so keep it external like the node: built-ins.
                return callback(null, "commonjs " + request)
            }
            callback()
        }
    ],
    resolve: {
        modules: [path.resolve(__dirname, "node_modules"), "node_modules"],
        // Resolve extensionless imports to TypeScript sources as well, so
        // that JS modules can be converted to TS by renaming them.
        extensions: [".tsx", ".ts", ".jsx", ".js", ".mjs", ".json", ".wasm"],
        extensionAlias: {
            // Allow importing TS modules with a ".js" suffix.
            ".js": [".ts", ".tsx", ".jsx", ".js"]
        }
    },
    module: {
        // Emscripten/CJS glue (e.g. fonteditor-core's WOFF2 decoder) contains
        // guarded Node-only requires such as require(["fs"].join()); rspack
        // cannot statically analyze those. They are never executed in the
        // browser, so downgrade the "critical dependency" warnings.
        parser: {
            javascript: {
                unknownContextCritical: false,
                exprContextCritical: false
            }
        },
        rules: [
            {
                // TypeScript sources (e.g. the admin document editor in a
                // Django app's static/js folder) are transpiled with the
                // built-in SWC loader.
                test: /\.tsx?$/,
                use: [
                    {
                        loader: "builtin:swc-loader",
                        options: {
                            jsc: {
                                parser: {
                                    syntax: "typescript",
                                    tsx: true
                                },
                                target: "es2020"
                            }
                        }
                    }
                ]
            },
            {
                test: /\.js$/,
                use: ["source-map-loader"],
                enforce: "pre",
                // @mathjax/mathjax-newcm-font ships prebuilt files whose
                // source maps reference sources that are not included in the
                // package (e.g. ts/*.ts), which makes source-map-loader warn
                // for every file.
                exclude: [/@mathjax[\\/]mathjax-newcm-font/]
            },
            {
                test: /\.(gz)$/,
                type: "asset/resource"
            },
            {
                test: /\.(wasm)$/,
                type: "asset/resource"
            }
        ]
    },
    output: {
        path: transpile.OUT_DIR,
        chunkFilename: "[id]-" + transpile.VERSION + ".js",
        publicPath: transpile.BASE_URL,
        crossOriginLoading: "anonymous"
    },
    plugins: [
        new rspack.DefinePlugin(predefinedVariables),
        new WorkboxPlugin.GenerateSW({
            clientsClaim: true,
            maximumFileSizeToCacheInBytes: 8 * 1024 * 1024, // 8 MB hard cap
            skipWaiting: true,
            inlineWorkboxRuntime: true,
            swDest: "sw.js",
            disableDevLogs: true,
            exclude: [
                "admin_console.js",
                "maintenance.js",
                "schema_export.js",
                "test_caret.js",
                "document_template_admin.js",
                "**/.*",
                "**/*.map",
                "**/*.wasm",
                "**/*.gz"
            ],
            manifestTransforms: [
                manifestEntries => ({
                    // Filter here too: Workbox's `exclude` does not filter
                    // additionalManifestEntries or all emitted asset paths.
                    manifest: manifestEntries
                        .filter(entry => isPrecacheableUrl(entry.url))
                        .map(entry => {
                            if (
                                !entry.url.includes(String(transpile.VERSION))
                            ) {
                                entry.url += `?v=${transpile.VERSION}`
                            }
                            return entry
                        })
                })
            ],
            additionalManifestEntries: transpile.STATIC_FRONTEND_FILES.filter(
                url => isPrecacheableUrl(url)
            )
                .map(url => {
                    if (url.includes("/fonts/")) {
                        return {url, revision: transpile.VERSION.toString()}
                    } else {
                        return {
                            url: `${url}?v=${transpile.VERSION}`,
                            revision: null
                        }
                    }
                })
                .concat(
                    ["/", "/api/jsi18n/", "/manifest.json"].map(url => ({
                        url,
                        revision: transpile.VERSION.toString()
                    }))
                )
        })
    ],
    entry: transpile.ENTRIES
}
