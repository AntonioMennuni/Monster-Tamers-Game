// Controlli statici del JavaScript del browser e del runner dei test, senza inviare il codice a servizi esterni.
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
