import js from "@eslint/js";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["**/dist/**", "**/node_modules/**", "**/coverage/**", "**/generated/**", "web/e2e/.stack/**", "**/test-results/**", "**/playwright-report/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.tsx"],
    rules: {
      // React may run a state updater after it has put the old text back in the box, so an
      // updater that reads the event can save an empty value. Read it into a constant first.
      "no-restricted-syntax": [
        "error",
        {
          selector:
            "CallExpression[callee.name=/^set[A-Z]/] > ArrowFunctionExpression MemberExpression[object.type='MemberExpression'][object.property.name=/^(target|currentTarget)$/]",
          message: "Read event.target into a constant before calling the state setter, not inside its updater.",
        },
      ],
    },
  },
);
