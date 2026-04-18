# Stress Detection AI — Project Implementation Flowchart

## 1. Application Entry Flow

```mermaid
flowchart TD
    A[App Start] --> B[Set Page Config]
    B --> C[Load Custom CSS]
    C --> D[init_session_state]
    D --> E{Auth Valid?}
    E -->|No| F[show_login_page]
    E -->|Yes| G[Render Main App]
    F --> H[User Login]
    H --> I{Credentials OK?}
    I -->|Yes| J[set_auth_query_params]
    J --> G
    I -->|No| F
```

## 2. Main App Navigation Flow

```mermaid
flowchart TD
    A[Main App] --> B[Sidebar: Page Radio]
    B --> C{Selected Page}
    C -->|Home| D[Home Page]
    C -->|Predict Stress| E[Predict Stress Page]
    C -->|Long-Term Analytics| F[Long-Term Analytics Page]
    C -->|Model Results| G[Model Results Page]
    C -->|Data Explorer| H[Data Explorer Page]
    C -->|About| I[About Page]
```

## 3. Predict Stress Flow (Core Prediction Pipeline)

```mermaid
flowchart TD
    A[Predict Stress Page] --> B[Load Model & Scaler]
    B --> C[User Input: HR, RMSSD, SCL]
    C --> D[Click Predict Button]
    D --> E[Build input_data array]
    E --> F[Handle NaN/inf]
    F --> G[scaler.transform]
    G --> H[model.predict_proba]
    H --> I[stress_prob = prob[0] * 100]
    I --> J{stress_prob range?}
    J -->|< 40%| K[NO STRESS]
    J -->|40-60%| L[MODERATE STRESS]
    J -->|> 60%| M[HIGH STRESS]
    K --> N[Display Result]
    L --> N
    M --> N
    N --> O[Show Gauge & Probability Bars]
    O --> P[Show Feature Contributions]
    P --> Q[Show Recommendations]
    Q --> R[save_stress_log_to_csv]
    R --> S[Log to session_state]
```

## 4. Stress Prediction Logic (Categorization)

```mermaid
flowchart LR
    A[Stress Probability %] --> B{< 40?}
    B -->|Yes| C[😊 NO STRESS]
    B -->|No| D{<= 60?}
    D -->|Yes| E[😐 MODERATE STRESS]
    D -->|No| F[😰 HIGH STRESS]
```

## 5. Long-Term Analytics Flow

```mermaid
flowchart TD
    A[Long-Term Analytics] --> B{stress_log >= 3?}
    B -->|No| C[Show 'Log more data' message]
    B -->|Yes| D[Load stress_log from session/CSV]
    D --> E[Build log_df DataFrame]
    E --> F[Weekly Stress Report]
    F --> G[Recovery Score Calculation]
    G --> H[Stress Zones Breakdown]
    H --> I[Pre-emptive Stress Alert]
    I --> J[Trend Analysis]
    J --> K[Sleep Quality Impact Predictor]
    K --> L{Load sleep_data.csv?}
    L -->|Yes| M[Merge with daily stress]
    L -->|No| N[Generate simulated sleep data]
    M --> O[Charts & Insights]
    N --> O
    O --> P[Correlation Summary]
```

## 6. Data Persistence Flow

```mermaid
flowchart TD
    A[Stress Log Update] --> B{Source}
    B -->|Predict Stress| C[Append to stress_log]
    B -->|Quick Log| C
    B -->|Generate Sample| C
    B -->|Clear All| D[stress_log = []]
    C --> E[save_stress_log_to_csv]
    D --> E
    E --> F[Write to Final_CSVs/stress_log.csv]
    G[App Load] --> H[load_stress_log_from_csv]
    H --> I[Populate session_state.stress_log]
```

## 7. Authentication Flow

```mermaid
flowchart TD
    A[Page Load] --> B[check_auth_from_query]
    B --> C{Token in URL?}
    C -->|Yes| D[verify_auth_token]
    D --> E{Valid?}
    E -->|Yes| F[Set session_state.authenticated]
    C -->|No| G{session_state.authenticated?}
    G -->|Yes| F
    G -->|No| H[Show Login Page]
    E -->|No| H
    F --> I[Render Main App]
```

## 8. Model Loading Flow

```mermaid
flowchart TD
    A[Predict Stress Page] --> B[@st.cache_resource load_model]
    B --> C{models/ exist?}
    C -->|Yes| D[Load swell_rf_model.pkl]
    D --> E[Load swell_scaler.pkl]
    E --> F[Load swell_metadata.pkl]
    F --> G[Return model, scaler, metadata]
    C -->|No| H[Show error / use fallback]
```

## 9. Sleep Quality Predictor Flow (Long-Term Analytics)

```mermaid
flowchart TD
    A[Sleep Section] --> B[Load sleep_data.csv]
    B --> C{File exists & valid?}
    C -->|No| D[Simulate sleep from stress]
    C -->|Yes| E[Use real sleep data]
    D --> F[Merge daily_stress + sleep]
    E --> F
    F --> G{sleep_model.pkl exists?}
    G -->|Yes| H[Predict sleep metrics]
    G -->|No| I[Charts only]
    H --> J[Actual vs Predicted charts]
    I --> K[Actual only charts]
    J --> L[Correlation insight]
    K --> L
```

## 10. Overall System Architecture

```mermaid
flowchart TB
    subgraph UI["Streamlit UI"]
        Login[Login Page]
        Home[Home]
        Predict[Predict Stress]
        Analytics[Long-Term Analytics]
        Results[Model Results]
        Explorer[Data Explorer]
        About[About]
    end

    subgraph Backend["Backend Logic"]
        Auth[Authentication]
        Model[ML Model]
        Scaler[StandardScaler]
    end

    subgraph Data["Data Storage"]
        StressCSV[(stress_log.csv)]
        SleepCSV[(sleep_data.csv)]
    end

    subgraph Models["Model Artifacts"]
        RF[(swell_rf_model.pkl)]
        SC[(swell_scaler.pkl)]
    end

    Login --> Auth
    Auth --> Home
    Predict --> Model
    Model --> RF
    Model --> SC
    Predict --> Scaler
    Predict --> StressCSV
    Analytics --> StressCSV
    Analytics --> SleepCSV
```

---

## Quick Reference: Key Functions

| Function | Purpose |
|----------|---------|
| `init_session_state()` | Initialize session variables, auth, stress_log |
| `load_stress_log_from_csv()` | Load stress log from CSV on app start |
| `save_stress_log_to_csv()` | Persist stress log to CSV after updates |
| `load_model()` | Load RF model, scaler, metadata (cached) |
| `generate_sample_data()` | Create demo stress readings for analytics |
| `check_auth_from_query()` | Restore auth from URL token on refresh |
| `set_auth_query_params()` | Set URL params after login for persistence |
