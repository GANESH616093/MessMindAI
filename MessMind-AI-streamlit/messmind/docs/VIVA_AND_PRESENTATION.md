# Presentation outline and viva preparation

## 12-slide outline
1. Title, team, problem (food waste in hostel messes: cost, hunger from shortages, environment)
2. Objectives (the six questions a manager must answer)
3. System architecture (ARCHITECTURE.md diagram)
4. Data: simulated generator, schema, how to swap in real records
5. ML design: two targets, features, leakage-free time split
6. Model comparison table + baseline (show the honest numbers and the disclaimer)
7. Quantity calculator: attendance x grams x buffer x recipe x stock
8. Waste monitoring: leftovers vs plate waste, recommendations
9. Dashboard / reports demo (live)
10. Security and roles
11. Limitations and ethics
12. Future work and conclusion

## Likely viva questions
* **Why compare against a historical average?** Without a baseline a "good" RMSE means nothing; the model must beat the simple rule a manager already uses. The baseline can win, and then it is selected.
* **Why TimeSeriesSplit and not k-fold?** Shuffled folds let the model see the future (leakage) and overstate accuracy.
* **Your R² is very high - is it real?** No: data is simulated from rules, so it is learnable. It validates the pipeline, not real-world accuracy. Real metrics need real records.
* **Why predict grams per student instead of kilograms?** It separates "how many come" from "how much each takes", so the same dish model works for any attendance, and what-if attendance is trivial.
* **Why add shortage to served when computing demand?** Otherwise sold-out dishes look unpopular (censored demand).
* **Why not combine leftovers and plate waste?** Different causes and fixes: leftovers = over-production (kitchen planning); plate waste = taste/portion (menu/recipe). Cooking less does not fix plate waste.
* **How is student feedback used?** Only as a preference score (menu appeal) - never as attendance, because responses are optional and self-selected.
* **How does it handle a new dish or no data?** Serving-size prior -> baseline -> ML as history grows; UI labels the mode.
* **How is the buffer chosen?** Default 7%; reduced 3 points if the dish's recent leftovers exceed 10%, increased 5 points if it ran short on >15% of services; capped 0-25%.
* **How are savings estimated, and what are the limits?** Avoidable waste = prepared kg above (demand x 1.07), valued at ingredient cost. It is a potential, not realised, saving and assumes recipes/costs are accurate.
* **Security?** Hashed passwords, JWT, role checks on the server (not just hidden buttons), validation, throttling.
* **What would you do next?** Real data collection for a semester, per-dish waste-cause tagging, SMS/WhatsApp alerts, Postgres, scheduled retraining, a mobile attendance counter (QR/ID swipe).

## Limitations to state openly
Simulated data; 12 unclear dish names and all recipes/serving sizes are estimates to be verified; weather by climatology unless live API enabled; costs/recipes are estimates; SQLite suits one mess, not a campus-wide multi-tenant system.
