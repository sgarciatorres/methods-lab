# Installs the R packages the HTE demo uses. Tested with R 4.5.1.
pkgs <- c("ranger", "grf", "glmnet", "xgboost", "rpart", "sandwich", "jsonlite")
missing <- setdiff(pkgs, rownames(installed.packages()))
if (length(missing)) install.packages(missing, repos = "https://cloud.r-project.org")
