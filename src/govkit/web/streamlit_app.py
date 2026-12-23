# `govkit app` runs this file. It sits in web/ rather than beside the modules
# because Streamlit puts the script's folder first on the import path, where
# govkit's own module names could hide others.
from govkit.app import main

main()
