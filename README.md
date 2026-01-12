# Inventor Data Matrix Engraver

![Application GUI Showcase](assets/gui-showcase.png)

A desktop utility designed to streamline the process of engraving Data Matrix codes onto 3D models in Autodesk Inventor. This tool converts image-based codes into precise CAD features, automating a manual, error-prone process.

## Key Features

-   **Code Detection**: Scan images for Data Matrix codes via drag-and-drop, paste, or file browsing.
-   **Multi-Code Selection**: Click on a code's bounding box when multiple codes are found.
-   **Image Cropping**: Non-destructive crop to isolate regions and improve detection.
-   **Live Inventor Integration**: Real-time checks ensure a valid, planar face is selected in an active Inventor document before proceeding.
-   **Automated CAD Generation**: Generates a precise 2D sketch block of the Data Matrix code and places it on the selected face in Inventor for user positioning.
-   **Parametric Engraving**: Finalizes the operation by creating a parametric `Extrude-Cut` feature with user-defined depth.

## Showcase: Final Result in Inventor

Below is an example of a Data Matrix code engraved onto a part using this tool.

![Final Engraved Result in Autodesk Inventor](assets/inventor-result.png)

## Getting Started

These instructions will get you a copy of the project up and running on your local machine.

### Prerequisites

-   Windows Operating System
-   Python 3.8+
-   Autodesk Inventor 2020 or newer

### Installation

1.  **Clone the repository:**
    ```sh
    git clone https://github.com/keecj/Data-Matrix-Engraver.git
    cd Data-Matrix-Engraver
    ```

2.  **Create a virtual environment (recommended):**
    ```sh
    python -m venv venv
    .\venv\Scripts\activate
    ```

3.  **Install the required libraries:**
    ```sh
    pip install -r requirements.txt
    ```

## Usage

The application supports two primary workflows: **detecting** a code from an image or **generating** a new code from text.

1.  **Prepare in Inventor:**
    *   Open Autodesk Inventor and load the part file you wish to engrave.
    *   Select a single, flat (planar) face on your model where the engraving will be placed.

2.  **Run the Application:**
    *   Launch the program by running `python app.py`.

3.  **Provide the Code Data (Choose one method):**

    *   **A) To Detect a Code from an Image:**
        *   Load an image containing a Data Matrix code by dragging-and-dropping, clicking "Browse File," or pasting from the clipboard (Ctrl+V).
        *   The application will automatically detect and highlight codes. If multiple are found, simply click the bounding box of the one you want to use.
        *   The detected information will populate the "Code Data" field.

    *   **B) To Generate a New Code from Text:**
        *   Simply type or paste the text you want to encode directly into the **"Code Data"** field. The application will generate the Data Matrix from this input.

4.  **Set Engraving Parameters:**
    *   Verify the content in the "Code Data" field is correct.
    *   Adjust the physical **"Matrix Size"** (in mm) and the **"Engrave Depth"** (in mm) as needed.

5.  **Generate the Sketch:**
    *   Click the **"Generate in Inventor"** button.
    *   The application will create a sketch of the Data Matrix on the face you selected in Inventor. The application will now wait for you to position it.

6.  **Position and Finalize:**
    *   Switch to your Inventor window and move the generated sketch block to the exact position you want.
    *   Once you are satisfied, return to the application and click **"Confirm Engrave"** to create the final, permanent cut feature.

## License

This project is licensed under the **GNU General Public License v3.0** - see the [LICENSE](LICENSE) file for details. This is a requirement due to the use of PyQt6 under its free GPL license.