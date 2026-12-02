import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import mdx from "@mdx-js/rollup";
import remarkGfm from "remark-gfm";
import rehypeSlug from "rehype-slug";
import rehypeShiki from "@shikijs/rehype";

const warmKnockEspressoShikiTheme = {
  name: "warmknock-espresso",
  type: "dark" as const,
  colors: {
    "editor.background": "#231B18",
    "editor.foreground": "#FBF5EC",
  },
  settings: [
    {
      settings: {
        background: "#231B18",
        foreground: "#FBF5EC",
      },
    },
    {
      scope: ["comment", "punctuation.definition.comment"],
      settings: {
        foreground: "#A89688",
        fontStyle: "italic",
      },
    },
    {
      scope: [
        "keyword",
        "storage.type",
        "storage.modifier",
        "keyword.operator.new",
        "punctuation.definition.tag",
      ],
      settings: {
        foreground: "#F6A868",
      },
    },
    {
      scope: [
        "string",
        "string.quoted",
        "constant.other.symbol",
        "markup.inline.raw",
      ],
      settings: {
        foreground: "#FAD29E",
      },
    },
    {
      scope: [
        "entity.name.function",
        "support.function",
        "variable.parameter",
        "entity.other.attribute-name",
        "support.type.property-name",
      ],
      settings: {
        foreground: "#9EC2F6",
      },
    },
    {
      scope: [
        "constant.numeric",
        "constant.language",
        "constant.character",
        "entity.name.type",
        "entity.name.tag",
      ],
      settings: {
        foreground: "#E08B6B",
      },
    },
    {
      scope: ["variable", "support.variable", "punctuation"],
      settings: {
        foreground: "#EDE1D4",
      },
    },
  ],
};

export default defineConfig({
  base: "./",
  plugins: [
    {
      enforce: "pre",
      ...mdx({
        providerImportSource: "@mdx-js/react",
        remarkPlugins: [remarkGfm],
        rehypePlugins: [
          rehypeSlug,
          [
            rehypeShiki,
            {
              theme: warmKnockEspressoShikiTheme,
            },
          ],
        ],
      }),
    },
    react({ include: /\.(jsx|tsx|mdx|md)$/ }),
  ],
  build: {
    target: "es2022",
    sourcemap: false,
    cssCodeSplit: false,
    rollupOptions: {
      input: {
        main: "./index.html",
        docs: "./docs.html",
      },
      output: {
        manualChunks: {
          vendor: ["react", "react-dom", "react-dom/client"],
          motion: ["gsap", "lenis"],
        },
      },
    },
  },
});
