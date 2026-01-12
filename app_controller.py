import os
import cv2
import tempfile
import numpy as np
import win32com.client
from pylibdmtx.pylibdmtx import decode
from pystrich.datamatrix import DataMatrixEncoder

def process_image(source):
    """Analyzes an image to find all Data Matrix codes."""
    found_codes = []
    img = None
    try:
        if isinstance(source, str):
            img = cv2.imdecode(np.fromfile(source, dtype=np.uint8), cv2.IMREAD_COLOR)
        else:
            img = source

        if img is None: return []

        img_h, _, _ = img.shape
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
        sharpened = cv2.filter2D(gray, -1, kernel)

        raw_results = decode(sharpened, timeout=800, max_count=200)
        if not raw_results:
            raw_results = decode(gray, timeout=800, max_count=200)

        for res in raw_results:
            rect = res.rect
            x, y, w, h = rect.left, rect.top, rect.width, rect.height
            flipped_y = img_h - y - h
            code_info = {'data': res.data.decode('utf-8'), 'rect': (x, flipped_y, w, h)}
            found_codes.append(code_info)
            
    except Exception as e:
        print(f"Image Error: {e}")
        return []
    return found_codes

def _connect():
    try:
        return win32com.client.GetActiveObject("Inventor.Application")
    except:
        return None

def _get_ilogic(app):
    try:
        addin_id = "{3BDD8D79-2179-4B11-8A5A-257B1C0263AC}"
        addin = app.ApplicationAddIns.ItemById(addin_id)
        if not addin.Activated: addin.Activate()
        return addin.Automation
    except:
        return None

def check_valid_selection():
    """STRICT MODE: Must be exactly ONE Face, and must be Planar."""
    app = _connect()
    if not app: return False, "Inventor not found/open."
    
    try:
        if app.ActiveDocument is None: return False, "No document open."
        select_set = app.ActiveDocument.SelectSet
        
        if select_set.Count == 0: 
            return False, "Please select a FACE."
        if select_set.Count > 1:
            return False, "Too many selections. Select ONLY ONE face."
        
        obj = select_set.Item(1)
        
        if obj.Type not in [83886096, 67119408]:
            return False, "Selection is not a Face."

        try:
            s_type = obj.SurfaceType
            if s_type == 57346 or s_type == 5890:
                return True, "Ready to Generate."
            else:
                return False, "Surface is CURVED. Select a FLAT face."
        except:
            return False, "Invalid Geometry."

    except:
        return False, "Inventor state invalid."

def _generate_grid(text):
    """Generates 0/1 grid."""
    temp_path = None
    try:
        encoder = DataMatrixEncoder(text)
        
        # Create a named temporary file that is automatically handled
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as temp_file:
            temp_path = temp_file.name
        
        encoder.save(temp_path, cellsize=10)
        img = cv2.imread(temp_path, 0)
        
        if img is None: 
            return []
        
        h, w = img.shape
        rows, cols = h // 10, w // 10
        grid = []
        for r in range(rows):
            row_data = []
            for c in range(cols):
                if img[int(r*10+5), int(c*10+5)] < 128:
                    row_data.append(1)
                else:
                    row_data.append(0)
            grid.append(row_data)
        
        arr = np.array(grid)
        if not np.any(arr): 
            return []
        
        r_idx = np.any(arr, axis=1)
        c_idx = np.any(arr, axis=0)
        return arr[r_idx][:, c_idx].tolist()
        
    except Exception:
        # We catch a specific exception to avoid hiding critical errors
        return []
    finally:
        # Ensure the temporary file is always deleted
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

def start_drafting(text_data, size_mm):
    """STEP 1: Create Sketch Block and Place it."""
    app = _connect()
    if not app: return None
    
    try:
        doc = app.ActiveDocument
        comp_def = doc.ComponentDefinition
        
        if doc.SelectSet.Count != 1:
            return {"error": "Please select exactly one face."}
            
        face = doc.SelectSet.Item(1)
        
        base_name = f"DM_{text_data}"
        feat_name = base_name
        counter = 0
        existing = [f.Name for f in comp_def.Features.ExtrudeFeatures]
        while feat_name in existing:
            counter += 1
            feat_name = f"{base_name}_{counter}"
        
        sketch_name = f"Sketch_{feat_name}"
        
        grid = _generate_grid(text_data)
        if not grid: return None
        
        block_def_name = f"BlockDef_{text_data}_{size_mm}"
        block_def = None
        for b in comp_def.SketchBlockDefinitions:
            if b.Name == block_def_name:
                block_def = b
                break
        
        tg = app.TransientGeometry
        
        if not block_def:
            block_def = comp_def.SketchBlockDefinitions.Add(block_def_name)
            rows, cols = len(grid), len(grid[0])
            cell_size = (size_mm / 10.0) / max(rows, cols) 
            
            for r in range(rows):
                for c in range(cols):
                    if grid[r][c] == 1:
                        x1 = c * cell_size
                        y1 = (rows - 1 - r) * cell_size
                        x2 = x1 + cell_size
                        y2 = y1 + cell_size
                        block_def.SketchLines.AddAsTwoPointRectangle(
                            tg.CreatePoint2d(x1, y1), tg.CreatePoint2d(x2, y2))

        try:
            sketch = comp_def.Sketches.Add(face)
            sketch.Name = sketch_name
        except:
            return {"error": "Surface is Curved or Invalid."}

        sketch.SketchBlocks.AddByDefinition(block_def, tg.CreatePoint2d(0, 0))
        
        app.ActiveView.Update()
        sketch.Edit()
        
        return {
            "sketch_name": sketch_name,
            "feature_name": feat_name
        }

    except Exception as e:
        print(f"Drafting Error: {e}")
        return None

def finalize_drafting(draft_info, depth_mm, paint_black=False):
    """
    STEP 2: Confirm and Extrude.
    Added 'paint_black' argument to handle optional coloring.
    """
    app = _connect()
    if not app: return False
    
    sketch_name = draft_info["sketch_name"]
    feat_name = draft_info["feature_name"]
    
    try:
        doc = app.ActiveDocument
        
        sketch_exists = False
        for s in doc.ComponentDefinition.Sketches:
            if s.Name == sketch_name:
                sketch_exists = True
                break
        
        if not sketch_exists: return True

        painting_block = ""
        if paint_black:
            painting_block = """
            ' --- AUTO-PAINT BLACK ---
            Dim oAsset As Asset = Nothing
            Dim targetColor As String = "Glossy - Black"
            
            ' 1. Check Document
            Try
                oAsset = oDoc.AppearanceAssets.Item(targetColor)
            Catch
            End Try
            
            ' 2. Check Libraries
            If oAsset Is Nothing Then
                For Each oLib As AssetLibrary In ThisApplication.AssetLibraries
                    Try
                        Dim libAsset As Asset = oLib.AppearanceAssets.Item(targetColor)
                        oAsset = libAsset.CopyTo(oDoc)
                        Exit For
                    Catch
                    End Try
                Next
            End If
            
            ' 3. Fallback
            If oAsset Is Nothing Then
                Try
                    oAsset = oDoc.AppearanceAssets.Item("Black")
                Catch
                End Try
            End If
            
            ' 4. Apply
            If Not oAsset Is Nothing And Not oFeat Is Nothing Then
                oFeat.Appearance = oAsset
            End If
            """

        vb_code = f"""
        Sub Main()
            Dim oDoc As PartDocument = ThisDoc.Document
            Dim oDef As ComponentDefinition = oDoc.ComponentDefinition
            Dim oSketch As PlanarSketch = oDef.Sketches.Item("{sketch_name}")
            
            Try
                oSketch.ExitEdit()
            Catch
            End Try
            
            Dim oProfile As Profile = oSketch.Profiles.AddForSolid()
            Dim oExtrudeDef As ExtrudeDefinition
            oExtrudeDef = oDef.Features.ExtrudeFeatures.CreateExtrudeDefinition(oProfile, kCutOperation)
            oExtrudeDef.SetDistanceExtent({depth_cm(depth_mm)}, kNegativeExtentDirection)
            
            Dim oFeat As ExtrudeFeature = Nothing
            Try
                oFeat = oDef.Features.ExtrudeFeatures.Add(oExtrudeDef)
            Catch
                oExtrudeDef.SetDistanceExtent({depth_cm(depth_mm)}, kPositiveExtentDirection)
                oFeat = oDef.Features.ExtrudeFeatures.Add(oExtrudeDef)
            End Try
            
            If Not oFeat Is Nothing Then
                oFeat.Name = "{feat_name}"
            End If
            
            {painting_block}
            
            Try
                iLogicVb.Automation.DeleteRule(oDoc, "Finalize_Matrix")
            Catch
            End Try
        End Sub
        """
        
        ilogic = _get_ilogic(app)
        rule_name = "Finalize_Matrix"
        try: ilogic.DeleteRule(doc, rule_name)
        except: pass
        try: ilogic.AddRule(doc, rule_name, vb_code)
        except: pass 
        
        return True
        
    except Exception as e:
        print(f"Finalize Error: {e}")
        return False

def depth_cm(mm):
    return mm / 10.0

def cancel_drafting(draft_info):
    """STEP 3: Cancel. Deletes the sketch."""
    app = _connect()
    if not app: return
    
    sketch_name = draft_info["sketch_name"]
    try:
        doc = app.ActiveDocument
        target_sketch = None
        for s in doc.ComponentDefinition.Sketches:
            if s.Name == sketch_name:
                target_sketch = s
                break
        
        if target_sketch:
            try:
                target_sketch.ExitEdit()
            except:
                pass
            target_sketch.Delete()
            
    except Exception as e:
        print(f"Cancel Error: {e}")