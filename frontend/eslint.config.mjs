// Apply local static and security checks to browser and test-runner JavaScript without uploading source code.
import security from "eslint-plugin-security";
export default [{
  files: ["*.js", "*.cjs"],
  languageOptions: { ecmaVersion: 2024, sourceType: "script" },
  plugins: { security },
  rules: {
    "no-eval": "error", "no-implied-eval": "error", "no-new-func": "error",
    "security/detect-eval-with-expression": "error",
    "security/detect-unsafe-regex": "error",
    "security/detect-new-buffer": "error"
  }
}];
