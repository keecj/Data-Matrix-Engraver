import sys
import os
from PyQt6.QtWidgets import (QApplication, QMainWindow, QLabel, QVBoxLayout, 
                             QWidget, QPushButton, QFileDialog, QMessageBox, 
                             QHBoxLayout, QStatusBar, QLineEdit, QCheckBox,
                             QFormLayout, QFrame, QSizePolicy, QTextEdit, QScrollArea)
from PyQt6.QtCore import (Qt, QRect, QPoint, QTimer, QPropertyAnimation, 
                          QEasingCurve, pyqtProperty, QObject, QThread, pyqtSignal)
from PyQt6.QtGui import QPixmap, QImage, QPainter, QColor, QPen, QFont, QAction, QKeySequence, QDoubleValidator

import app_controller as controller
import numpy as np
import cv2

# Theme Configuration
THEME = {
    'bg_primary': '#1a1d23',
    'bg_secondary': '#23272f',
    'bg_tertiary': '#2d3139',
    'accent_blue': '#4a9eff',
    'accent_blue_hover': '#6bb0ff',
    'accent_green': '#00d4aa',
    'accent_green_hover': '#00f5c4',
    'accent_red': '#ff5757',
    'accent_red_hover': '#ff7575',
    'text_primary': '#e8eaed',
    'text_secondary': '#9aa0a6',
    'text_tertiary': '#5f6368',
    'border_primary': '#3a3f47',
    'border_accent': '#4a9eff',
    'overlay_dark': 'rgba(0, 0, 0, 0.4)',
}

VALID_IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff')

class InventorWorker(QObject):
    """
    Runs Inventor tasks in a separate thread to prevent GUI freezes.
    """
    # Signal to report a successful result. The 'object' can carry any data type.
    finished = pyqtSignal(object) 
    # Signal to report an error with a message string.
    error = pyqtSignal(str)
    
    def __init__(self, function, *args, **kwargs):
        super().__init__()
        self.function = function
        self.args = args
        self.kwargs = kwargs

    def run(self):
        """Execute the long-running task."""
        try:
            result = self.function(*self.args, **self.kwargs)
            # If the function returns a result with an error key, treat it as an error
            if isinstance(result, dict) and "error" in result:
                self.error.emit(result["error"])
            else:
                self.finished.emit(result)
        except Exception as e:
            self.error.emit(f"An unexpected error occurred in the controller: {str(e)}")

class AnimatedButton(QPushButton):
    """Custom button with smooth hover animations"""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._scale = 1.0
        self.setGraphicsEffect(None)
        
    def enterEvent(self, event):
        super().enterEvent(event)
        self.animate_scale(1.02)
        
    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.animate_scale(1.0)
        
    def animate_scale(self, target):
        self._scale = target


class InteractiveImageLabel(QLabel):
    """Enhanced image display with interactive code selection and cropping"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._setup_default_state()
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(600, 400)
        
        self.main_window = parent
        self.original_pixmap = None
        self.found_codes = []
        self.selected_index = -1
        self.is_cropping = False
        self.crop_start_point = QPoint()
        self.crop_end_point = QPoint()
        self.image_draw_rect = QRect()
    
    def _setup_default_state(self):
        """Configure the empty state appearance"""
        self.setText("Drop an image here\nor paste from clipboard (Ctrl+V)")
        self.setStyleSheet(f"""
            QLabel {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {THEME['bg_secondary']}, stop:1 {THEME['bg_tertiary']});
                border: 2px dashed {THEME['border_primary']};
                border-radius: 12px;
                color: {THEME['text_tertiary']};
                font-size: 18px;
                font-weight: 500;
                padding: 40px;
            }}
        """)
    
    def set_image(self, q_image):
        """Load and display a new image"""
        self.original_pixmap = QPixmap.fromImage(q_image)
        self.found_codes = []
        self.selected_index = -1
        self.setText("")
        self.setStyleSheet(f"""
            QLabel {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border_primary']};
                border-radius: 8px;
            }}
        """)
        self.update()
    
    def set_codes(self, codes):
        """Update detected codes and handle auto-selection"""
        self.found_codes = codes
        if len(codes) == 1:
            self.selected_index = 0
            self.main_window.update_selection(codes[0]['data'])
        else:
            self.selected_index = -1
            self.main_window.update_selection("")
        self.update()
    
    def paintEvent(self, event):
        """Custom painting for image, bounding boxes, and crop rectangle"""
        super().paintEvent(event)
        if not self.original_pixmap:
            return
            
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        widget_rect = self.rect()
        scaled_pixmap = self.original_pixmap.scaled(
            widget_rect.size(), 
            Qt.AspectRatioMode.KeepAspectRatio, 
            Qt.TransformationMode.SmoothTransformation
        )
        
        self.image_draw_rect = scaled_pixmap.rect()
        self.image_draw_rect.moveCenter(widget_rect.center())
        painter.drawPixmap(self.image_draw_rect.topLeft(), scaled_pixmap)
        
        if self.found_codes:
            self._draw_code_boxes(painter, scaled_pixmap)
        
        if self.is_cropping and not self.crop_start_point.isNull():
            self._draw_crop_rectangle(painter)
    
    def _draw_code_boxes(self, painter, scaled_pixmap):
        """Draw bounding boxes around detected codes"""
        scale = scaled_pixmap.width() / self.original_pixmap.width() if self.original_pixmap.width() > 0 else 1
        offset = self.image_draw_rect.topLeft()
        
        for i, code in enumerate(self.found_codes):
            rect_data = code['rect']
            box = QRect(
                int(rect_data[0] * scale + offset.x()),
                int(rect_data[1] * scale + offset.y()),
                int(rect_data[2] * scale),
                int(rect_data[3] * scale)
            )
            
            is_selected = i == self.selected_index
            color = QColor(THEME['accent_green']) if is_selected else QColor(THEME['accent_blue'])
            
            pen = QPen(color)
            pen.setWidth(3 if is_selected else 2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box)
            
            if is_selected:
                painter.fillRect(box, QColor(0, 212, 170, 30))
    
    def _draw_crop_rectangle(self, painter):
        """Draw the crop selection rectangle"""
        pen = QPen(QColor(255, 193, 7))
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(QColor(255, 193, 7, 20))
        painter.drawRect(QRect(self.crop_start_point, self.crop_end_point))
    
    def mousePressEvent(self, event):
        """Handle mouse clicks for code selection or crop start"""
        if event.button() != Qt.MouseButton.LeftButton:
            return
            
        if self.is_cropping:
            self.crop_start_point = event.pos()
            self.crop_end_point = event.pos()
            self.update()
        else:
            self._handle_code_selection(event.pos())
    
    def _handle_code_selection(self, pos):
        """Select a code by clicking on its bounding box"""
        if not self.original_pixmap:
            return
            
        scale = self.image_draw_rect.width() / self.original_pixmap.width() if self.original_pixmap.width() > 0 else 1
        offset = self.image_draw_rect.topLeft()
        
        for i, code in enumerate(self.found_codes):
            rect_data = code['rect']
            box = QRect(
                int(rect_data[0] * scale + offset.x()),
                int(rect_data[1] * scale + offset.y()),
                int(rect_data[2] * scale),
                int(rect_data[3] * scale)
            )
            if box.contains(pos):
                self.selected_index = i
                self.main_window.update_selection(code['data'])
                self.update()
                return
        
        self.selected_index = -1
        self.main_window.update_selection("")
        self.update()
    
    def mouseMoveEvent(self, event):
        """Handle crop rectangle dragging"""
        if not event.buttons() & Qt.MouseButton.LeftButton:
            return
            
        if self.is_cropping and not self.crop_start_point.isNull():
            pos = event.pos()
            clamped_x = max(self.image_draw_rect.left(), min(pos.x(), self.image_draw_rect.right()))
            clamped_y = max(self.image_draw_rect.top(), min(pos.y(), self.image_draw_rect.bottom()))
            self.crop_end_point = QPoint(clamped_x, clamped_y)
            self.update()
    
    def mouseReleaseEvent(self, event):
        """Enable crop confirmation when rectangle is drawn"""
        if event.button() == Qt.MouseButton.LeftButton and self.is_cropping:
            if not self.crop_start_point.isNull():
                self.main_window.apply_crop_btn.setEnabled(True)
    
    def dragEnterEvent(self, event):
        """Accept drag events with image files"""
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()
    
    def dropEvent(self, event):
        """Handle dropped image files"""
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        if files:
            self.main_window.load_new_image(files[0])


class FocusClearingFrame(QFrame):
    """A QFrame that clears focus from any input widget when clicked."""
    def mousePressEvent(self, event):
        # Find which widget currently has focus in the entire application
        focused_widget = QApplication.focusWidget()
        
        # If a widget is focused, and it's a child of this frame, clear its focus
        if focused_widget and self.isAncestorOf(focused_widget):
            focused_widget.clearFocus()
            
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    """Main application window with modern, clean interface"""
    
    def __init__(self):
        super().__init__()
        self._setup_window()
        self._init_state()
        self._create_ui()
        self._setup_shortcuts()
        self.set_ui_state_idle()
    
    def _setup_window(self):
        """Configure main window properties"""
        self.setWindowTitle("Data Matrix Engraver")
        self.resize(1000, 800)
        self.setStyleSheet(self._get_global_stylesheet())
    
    def _get_global_stylesheet(self):
        """Generate comprehensive application stylesheet"""
        return f"""
            QMainWindow {{
                background-color: {THEME['bg_primary']};
                color: {THEME['text_primary']};
            }}
            
            QLineEdit, QTextEdit {{
                background-color: {THEME['bg_tertiary']};
                border: 1px solid {THEME['border_primary']};
                border-radius: 6px;
                padding: 8px 12px;
                color: {THEME['text_primary']};
                font-size: 13px;
                selection-background-color: {THEME['accent_blue']};
            }}
            
            QLineEdit:focus, QTextEdit:focus {{
                border: 1px solid {THEME['accent_blue']};
                background-color: {THEME['bg_secondary']};
            }}
            
            QLabel {{
                color: {THEME['text_primary']};
            }}
            
            QPushButton {{
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: 600;
            }}
            
            QPushButton:disabled {{
                background-color: {THEME['bg_tertiary']};
                color: {THEME['text_tertiary']};
            }}
            
            QCheckBox {{
                color: {THEME['text_primary']};
                spacing: 8px;
                font-size: 13px;
            }}
            
            QCheckBox::indicator {{
                width: 20px;
                height: 20px;
                border: 2px solid {THEME['border_primary']};
                border-radius: 4px;
                background-color: {THEME['bg_tertiary']};
            }}
            
            QCheckBox::indicator:checked {{
                background-color: {THEME['accent_green']};
                border-color: {THEME['accent_green']};
            }}
            
            QStatusBar {{
                background-color: {THEME['bg_secondary']};
                color: {THEME['text_secondary']};
                border-top: 1px solid {THEME['border_primary']};
                font-size: 12px;
                padding: 4px;
            }}
            
            QFrame {{
                background-color: {THEME['bg_secondary']};
                border-radius: 8px;
            }}
        """
    
    def _init_state(self):
        """Initialize application state variables"""
        self.full_untouched_image = None
        self.current_view_image = None
        self.is_in_crop_mode = False
        self.current_draft_info = None
    
    def _create_ui(self):
        """Build the complete user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(16)
        
        self._create_header(main_layout)
        self._create_image_area(main_layout)
        self._create_control_panel(main_layout)
        self._create_status_bar()
    
    def _create_header(self, parent_layout):
        """Create application header with title and pin button"""
        header_layout = QHBoxLayout()
        
        title = QLabel("Data Matrix Engraver")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {THEME['text_primary']};")
        
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setToolTip("Keep window always on top")
        self.pin_btn.setFixedSize(36, 36)
        self.pin_btn.clicked.connect(self.toggle_pin)
        self.pin_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['bg_tertiary']};
                color: {THEME['text_secondary']};
                border-radius: 18px;
                font-size: 16px;
                padding: 0px; 
                margin: 0px;
            }}
            QPushButton:hover {{
                background-color: {THEME['bg_primary']};
            }}
            QPushButton:checked {{
                background-color: {THEME['accent_blue']};
                color: white;
            }}
        """)
        
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(self.pin_btn)
        
        parent_layout.addLayout(header_layout)
    
    def _create_image_area(self, parent_layout):
        """Create the main image display area"""
        self.image_label = InteractiveImageLabel(self)
        parent_layout.addWidget(self.image_label, stretch=1)
    
    def _create_control_panel(self, parent_layout):
        """Create the control panel with all inputs and buttons"""
        controls_frame = FocusClearingFrame()
        controls_layout = QVBoxLayout(controls_frame)
        controls_layout.setContentsMargins(20, 20, 20, 20)
        controls_layout.setSpacing(16)
        
        self._create_input_section(controls_layout)
        self._create_toolbar(controls_layout)
        self._create_action_buttons(controls_layout)
        self._create_footer(controls_layout)
        
        parent_layout.addWidget(controls_frame)
    
    def _create_input_section(self, parent_layout):
        """Create input fields for code data and parameters"""
        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        
        code_label = QLabel("Code Data:")
        code_label.setStyleSheet(f"font-weight: 600; color: {THEME['text_primary']};")
        self.text_input = QTextEdit()
        self.text_input.setFont(QFont("Segoe UI", 11))
        self.text_input.setFixedHeight(70)
        self.text_input.setPlaceholderText("Enter or select code data...")
        form_layout.addRow(code_label, self.text_input)
        
        validator = QDoubleValidator(0.001, 9999.999, 3)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        
        size_label = QLabel("Matrix Size:")
        size_label.setStyleSheet(f"font-weight: 600; color: {THEME['text_primary']};")
        size_container = QHBoxLayout()
        self.size_input = QLineEdit("10.0")
        self.size_input.setValidator(validator)
        self.size_input.setFixedWidth(100)
        size_unit = QLabel("mm")
        size_unit.setStyleSheet(f"color: {THEME['text_secondary']};")
        size_container.addWidget(self.size_input)
        size_container.addWidget(size_unit)
        size_container.addStretch()
        form_layout.addRow(size_label, size_container)
        
        depth_label = QLabel("Engrave Depth:")
        depth_label.setStyleSheet(f"font-weight: 600; color: {THEME['text_primary']};")
        depth_container = QHBoxLayout()
        self.depth_input = QLineEdit("0.2")
        self.depth_input.setValidator(validator)
        self.depth_input.setFixedWidth(100)
        depth_unit = QLabel("mm")
        depth_unit.setStyleSheet(f"color: {THEME['text_secondary']};")
        depth_container.addWidget(self.depth_input)
        depth_container.addWidget(depth_unit)
        depth_container.addStretch()
        form_layout.addRow(depth_label, depth_container)
        
        parent_layout.addLayout(form_layout)
    
    def _create_toolbar(self, parent_layout):
        """Create toolbar with image manipulation tools"""
        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(8)
        
        btn_style = f"""
            QPushButton {{
                background-color: {THEME['bg_tertiary']};
                color: {THEME['text_primary']};
            }}
            QPushButton:hover {{
                background-color: {THEME['bg_primary']};
            }}
        """
        
        self.crop_btn = QPushButton("✂️ Crop Tool")
        self.crop_btn.clicked.connect(self.enter_crop_mode)
        self.crop_btn.setStyleSheet(btn_style)
        
        self.reset_view_btn = QPushButton("↻ Reset View")
        self.reset_view_btn.clicked.connect(self.reset_view)
        self.reset_view_btn.setStyleSheet(btn_style)
        
        self.apply_crop_btn = QPushButton("✓ Apply Crop")
        self.apply_crop_btn.clicked.connect(self.perform_crop)
        self.apply_crop_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_green']};
                color: white;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_green_hover']};
            }}
        """)
        
        self.cancel_crop_btn = QPushButton("✕ Cancel")
        self.cancel_crop_btn.clicked.connect(self.exit_crop_mode)
        self.cancel_crop_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_red']};
                color: white;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_red_hover']};
            }}
        """)
        
        self.toolbar.addWidget(self.crop_btn)
        self.toolbar.addWidget(self.reset_view_btn)
        self.toolbar.addStretch()
        self.toolbar.addWidget(self.apply_crop_btn)
        self.toolbar.addWidget(self.cancel_crop_btn)
        
        parent_layout.addLayout(self.toolbar)
    
    def _create_action_buttons(self, parent_layout):
        """Create main action buttons"""
        self.action_layout = QHBoxLayout()
        self.action_layout.setSpacing(12)
        
        self.browse_btn = QPushButton("📁 Browse File")
        self.browse_btn.setFixedHeight(48)
        self.browse_btn.clicked.connect(self.open_file_dialog)
        self.browse_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_blue']};
                color: white;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_blue_hover']};
            }}
        """)
        
        self.generate_btn = QPushButton("⚡ Generate in Inventor")
        self.generate_btn.setFixedHeight(48)
        self.generate_btn.clicked.connect(self.start_generation)
        self.generate_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_green']};
                color: white;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_green_hover']};
            }}
            QPushButton:disabled {{
                background-color: {THEME['bg_tertiary']};
                color: {THEME['text_tertiary']};
            }}
        """)
        
        self.confirm_engrave_btn = QPushButton("✓ Confirm Engrave")
        self.confirm_engrave_btn.setFixedHeight(48)
        self.confirm_engrave_btn.clicked.connect(self.confirm_engraving)
        self.confirm_engrave_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_green']};
                color: white;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_green_hover']};
            }}
        """)
        
        self.paint_black_chk = QCheckBox("🎨 Paint engraving black")
        self.paint_black_chk.setChecked(False)
        
        self.cancel_engrave_btn = QPushButton("✕ Cancel")
        self.cancel_engrave_btn.setFixedHeight(48)
        self.cancel_engrave_btn.clicked.connect(self.cancel_engraving)
        self.cancel_engrave_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_red']};
                color: white;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background-color: {THEME['accent_red_hover']};
            }}
        """)
        
        self.action_layout.addWidget(self.browse_btn)
        self.action_layout.addWidget(self.generate_btn)
        self.action_layout.addWidget(self.confirm_engrave_btn)
        self.action_layout.addWidget(self.cancel_engrave_btn)
        
        parent_layout.addLayout(self.action_layout)
        
        checkbox_layout = QHBoxLayout()
        checkbox_layout.addStretch()
        checkbox_layout.addWidget(self.paint_black_chk)
        checkbox_layout.addStretch()
        parent_layout.addLayout(checkbox_layout)
    
    def _create_footer(self, parent_layout):
        """Create footer with version info"""
        footer = QLabel("v1.0 by keecj")
        footer.setAlignment(Qt.AlignmentFlag.AlignRight)
        footer.setStyleSheet(f"color: {THEME['text_tertiary']}; font-size: 11px; font-style: italic;")
        parent_layout.addWidget(footer)
    
    def _create_status_bar(self):
        """Create status bar with split display"""
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        self.inventor_status_label = QLabel("Inventor: Checking...")
        self.inventor_status_label.setStyleSheet(f"color: {THEME['text_secondary']}; padding: 0 12px;")
        self.status_bar.addPermanentWidget(self.inventor_status_label)
        
        self.status_bar.showMessage("Ready to process images")
    
    def _setup_shortcuts(self):
        """Configure keyboard shortcuts"""
        paste_action = QAction(self)
        paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        paste_action.triggered.connect(self.handle_paste)
        self.addAction(paste_action)
    
    def set_ui_state_idle(self):
        """Configure UI for idle state"""
        self.current_draft_info = None
        
        self.generate_btn.setVisible(True)
        self.confirm_engrave_btn.setVisible(False)
        self.cancel_engrave_btn.setVisible(False)
        self.paint_black_chk.setVisible(False)
        
        self.browse_btn.setVisible(True)
        self.browse_btn.setEnabled(True)
        self.text_input.setEnabled(True)
        self.size_input.setEnabled(True)
        self.depth_input.setEnabled(True)
        
        has_image = self.current_view_image is not None
        self.crop_btn.setVisible(has_image)
        self.crop_btn.setEnabled(has_image)
        self.reset_view_btn.setVisible(has_image)
        self.reset_view_btn.setEnabled(has_image and self.full_untouched_image != self.current_view_image)
        self.apply_crop_btn.setVisible(False)
        self.cancel_crop_btn.setVisible(False)
        
        self.poll_timer = QTimer()
        self.poll_timer.timeout.connect(self.check_inventor_status)
        self.poll_timer.start(500)
    
    def set_ui_state_drafting(self):
        """Configure UI for drafting state"""
        self.generate_btn.setVisible(False)
        self.confirm_engrave_btn.setVisible(True)
        self.cancel_engrave_btn.setVisible(True)
        self.paint_black_chk.setVisible(True)
        
        self.browse_btn.setVisible(False)
        self.browse_btn.setEnabled(False)
        self.crop_btn.setEnabled(False)
        self.crop_btn.setVisible(False)
        self.reset_view_btn.setVisible(False)
        self.text_input.setEnabled(False)
        self.size_input.setEnabled(False)
        self.depth_input.setEnabled(True)
        
        self.poll_timer.stop()
        self.status_bar.showMessage("Position the matrix in Inventor, then click Confirm")
        self.inventor_status_label.setText("Inventor: Drafting Mode")
        self.inventor_status_label.setStyleSheet(f"color: {THEME['accent_blue']}; font-weight: 600;")

    def set_ui_state_processing(self, message):
        """Configure UI for a locked state while a background task is running."""
        self.status_bar.showMessage(message)
        
        # Disable all interactive controls that shouldn't be used during a task
        self.browse_btn.setEnabled(False)
        self.text_input.setEnabled(False)
        self.size_input.setEnabled(False)
        self.depth_input.setEnabled(False)
        self.crop_btn.setEnabled(False)
        self.reset_view_btn.setEnabled(False)

    def check_inventor_status(self):
        """Poll Inventor connection and selection status"""
        if self.current_draft_info:
            return
        
        from PyQt6.QtCore import QThread
        
        try:
            is_valid, message = controller.check_valid_selection()
            self.inventor_status_label.setText(f"Inventor: {message}")
            
            if is_valid:
                self.generate_btn.setEnabled(True)
                self.inventor_status_label.setStyleSheet(f"color: {THEME['accent_green']}; font-weight: 600;")
            else:
                self.generate_btn.setEnabled(False)
                self.generate_btn.setToolTip(message)
                self.inventor_status_label.setStyleSheet(f"color: {THEME['accent_red']};")
        except:
            self.inventor_status_label.setText("Inventor: Connection Error")
            self.inventor_status_label.setStyleSheet(f"color: {THEME['accent_red']};")
            self.generate_btn.setEnabled(False)
    
    def _validate_inputs(self):
        """Validate user inputs and enable/disable generate button accordingly"""
        if self.current_draft_info:
            return
        
        code_text = self.text_input.toPlainText().strip()
        size_text = self.size_input.text().strip()
        depth_text = self.depth_input.text().strip()
        
        is_valid = True
        tooltip_parts = []
        
        if not code_text:
            is_valid = False
            tooltip_parts.append("Enter code data")
        
        try:
            matrix_size = float(size_text) if size_text else 0
            if matrix_size <= 0:
                is_valid = False
                tooltip_parts.append("Matrix size must be > 0")
        except ValueError:
            is_valid = False
            tooltip_parts.append("Invalid matrix size")
        
        try:
            depth = float(depth_text) if depth_text else 0
            if depth <= 0:
                is_valid = False
                tooltip_parts.append("Engrave depth must be > 0")
        except ValueError:
            is_valid = False
            tooltip_parts.append("Invalid engrave depth")
        
        if tooltip_parts:
            self.generate_btn.setEnabled(False)
            self.generate_btn.setToolTip(" • " + "\n • ".join(tooltip_parts))
        else:
            self.generate_btn.setEnabled(True)
            self.generate_btn.setToolTip("Ready to generate")
    
    def toggle_pin(self, checked):
        """Toggle always-on-top window flag"""
        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()
    
    def _run_inventor_task(self, function, *args, on_finish, on_error, **kwargs):
        """Generic method to run any controller function in a background thread."""
        self.poll_timer.stop()
        
        self.thread = QThread()
        self.worker = InventorWorker(function, *args, **kwargs)
        self.worker.moveToThread(self.thread)

        # Connect signals and slots
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(on_finish)
        self.worker.error.connect(on_error)
        
        # Clean up
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        
        self.thread.start()

    def start_generation(self):
        """Initiate Data Matrix generation in Inventor"""
        code_text = self.text_input.toPlainText().strip()
        if not code_text:
            QMessageBox.warning(self, "Missing Data", "Please enter code data before generating.")
            return
        try:
            matrix_size = float(self.size_input.text())
            if matrix_size <= 0: raise ValueError("Matrix size must be positive")
        except (ValueError, AttributeError):
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid matrix size > 0.")
            return
        
        # Disable button to prevent double-clicks
        self.generate_btn.setEnabled(False) # Still need to disable the trigger button
        self.set_ui_state_processing("Generating geometry in Inventor...")
        
        self._run_inventor_task(
            controller.start_drafting,
            code_text,
            matrix_size,
            on_finish=self._on_generation_finished,
            on_error=self._on_task_error
        )

    def _on_generation_finished(self, draft_info):
        """Callback for when start_drafting completes successfully."""
        if draft_info:
            self.current_draft_info = draft_info
            self.set_ui_state_drafting()
        else:
            self.status_bar.showMessage("Failed to start drafting. Check Inventor.")
            self.generate_btn.setEnabled(True) # Re-enable on failure

    def confirm_engraving(self):
        """Finalize engraving in Inventor"""
        try:
            engrave_depth = float(self.depth_input.text())
            if engrave_depth <= 0: raise ValueError("Depth must be positive")
        except (ValueError, AttributeError):
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid engrave depth > 0.")
            return

        self.confirm_engrave_btn.setEnabled(False)
        self.cancel_engrave_btn.setEnabled(False)
        self.set_ui_state_processing("Finalizing engraving...")
        
        paint_black = self.paint_black_chk.isChecked()
        self._run_inventor_task(
            controller.finalize_drafting,
            self.current_draft_info,
            engrave_depth,
            paint_black,
            on_finish=self._on_confirm_finished,
            on_error=self._on_task_error
        )
    
    def _on_confirm_finished(self, success):
        """Callback for when finalize_drafting completes."""
        if success:
            self.status_bar.showMessage("✓ Engraving completed successfully", 5000)
        else:
            self.status_bar.showMessage("Engraving process completed but may have failed.")
        self.set_ui_state_idle()
        self.confirm_engrave_btn.setEnabled(True) # Re-enable for next time
        self.cancel_engrave_btn.setEnabled(True)

    def cancel_engraving(self):
        """Cancel the current drafting operation"""
        self.confirm_engrave_btn.setEnabled(False)
        self.cancel_engrave_btn.setEnabled(False)
        self.set_ui_state_processing("Cancelling draft...")

        self._run_inventor_task(
            controller.cancel_drafting,
            self.current_draft_info,
            on_finish=self._on_cancel_finished,
            on_error=self._on_task_error
        )

    def _on_cancel_finished(self, _):
        """Callback for when cancel_drafting completes."""
        self.status_bar.showMessage("Drafting cancelled")
        self.set_ui_state_idle()
        self.confirm_engrave_btn.setEnabled(True) # Re-enable for next time
        self.cancel_engrave_btn.setEnabled(True)

    def _on_task_error(self, error_message):
        """Generic error handler for worker threads."""
        QMessageBox.critical(self, "Inventor Task Error", error_message)
        self.status_bar.showMessage("An error occurred. Task aborted.")
        # Reset UI to a safe state
        self.set_ui_state_idle()
        self.confirm_engrave_btn.setEnabled(True)
        self.cancel_engrave_btn.setEnabled(True)
        self.generate_btn.setEnabled(True)
    
    def keyPressEvent(self, event):
        """Handle keyboard shortcuts"""
        if self.is_in_crop_mode:
            if event.key() == Qt.Key.Key_Escape:
                self.exit_crop_mode()
            elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self.apply_crop_btn.isEnabled():
                    self.perform_crop()
        else:
            super().keyPressEvent(event)
    
    def enter_crop_mode(self):
        """Enter crop mode for image selection"""
        if not self.current_view_image:
            self.status_bar.showMessage("Please load an image first", 3000)
            return
        
        self.is_in_crop_mode = True
        self.image_label.is_cropping = True
        self.image_label.setCursor(Qt.CursorShape.CrossCursor)
        self.status_bar.showMessage("Crop mode: Draw a rectangle to select area")
        
        self.crop_btn.setVisible(False)
        self.reset_view_btn.setVisible(False)
        self.browse_btn.setVisible(False)
        self.generate_btn.setVisible(False)
        self.apply_crop_btn.setVisible(True)
        self.cancel_crop_btn.setVisible(True)
        self.apply_crop_btn.setEnabled(False)
    
    def exit_crop_mode(self):
        """Exit crop mode and restore normal operation"""
        self.is_in_crop_mode = False
        self.image_label.is_cropping = False
        self.image_label.setCursor(Qt.CursorShape.ArrowCursor)
        self.image_label.crop_start_point = QPoint()
        self.image_label.crop_end_point = QPoint()
        self.image_label.update()
        
        self.crop_btn.setVisible(True)
        self.reset_view_btn.setVisible(True)
        self.browse_btn.setVisible(True)
        self.generate_btn.setVisible(True)
        self.apply_crop_btn.setVisible(False)
        self.cancel_crop_btn.setVisible(False)
        self.status_bar.showMessage("Ready")
    
    def perform_crop(self):
        """Apply the selected crop region"""
        if not self.current_view_image:
            return
        
        crop_rect_screen = QRect(
            self.image_label.crop_start_point, 
            self.image_label.crop_end_point
        ).normalized()
        
        pixmap = QPixmap.fromImage(self.current_view_image)
        scale = pixmap.width() / self.image_label.image_draw_rect.width() if self.image_label.image_draw_rect.width() > 0 else 1
        offset = self.image_label.image_draw_rect.topLeft()
        
        original_x = int((crop_rect_screen.x() - offset.x()) * scale)
        original_y = int((crop_rect_screen.y() - offset.y()) * scale)
        original_w = int(crop_rect_screen.width() * scale)
        original_h = int(crop_rect_screen.height() * scale)
        
        crop_rect_original = QRect(original_x, original_y, original_w, original_h)
        cropped_qimage = self.current_view_image.copy(crop_rect_original)
        
        self.exit_crop_mode()
        self._process_and_display_image(cropped_qimage)
        self.reset_view_btn.setEnabled(True)
    
    def reset_view(self):
        """Reset to the original uncropped image"""
        if self.full_untouched_image:
            self.exit_crop_mode()
            self._process_and_display_image(self.full_untouched_image)
            self.reset_view_btn.setEnabled(False)
            self.status_bar.showMessage("View reset to original image")
    
    def mousePressEvent(self, event):
        """Clear focus when clicking outside input fields"""
        self.clearFocus()
        super().mousePressEvent(event)
    
    def open_file_dialog(self):
        """Open file browser to select an image"""
        fname, _ = QFileDialog.getOpenFileName(
            self, 
            "Select Image", 
            "", 
            "Image Files (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)"
        )
        if fname:
            self.load_new_image(fname)
    
    def handle_paste(self):
        """Handle paste from clipboard"""
        clipboard = QApplication.clipboard()
        mime_data = clipboard.mimeData()
        
        if mime_data.hasImage():
            self.status_bar.showMessage("Loading pasted image...")
            self.load_new_image(clipboard.image())
        elif mime_data.hasUrls():
            urls = mime_data.urls()
            if urls:
                file_path = urls[0].toLocalFile()
                if os.path.splitext(file_path)[1].lower() in VALID_IMAGE_EXTENSIONS:
                    self.status_bar.showMessage("Loading pasted file...")
                    self.load_new_image(file_path)
    
    def load_new_image(self, source):
        """Load a new image from file path or QImage"""
        try:
            if isinstance(source, str):
                qimage = QImage(source)
            else:
                qimage = source
            
            if qimage.isNull():
                raise Exception("Failed to load image")

            # Check if the loaded image has an alpha channel (i.e., supports transparency)
            if qimage.hasAlphaChannel():

                background = QImage(qimage.size(), QImage.Format.Format_RGB32)

                background.fill(Qt.GlobalColor.white)

                painter = QPainter(background)
                painter.drawImage(0, 0, qimage)
                painter.end()

                qimage = background

            self.full_untouched_image = qimage.copy()
            self.current_view_image = qimage.copy()
            self.reset_view_btn.setEnabled(False)
            self._process_and_display_image(self.current_view_image)
            
        except Exception as e:
            QMessageBox.critical(self, "Image Error", f"Could not load image: {e}")
    
    def _process_and_display_image(self, qimage_to_process):
        """Process image for code detection and display results"""
        try:
            self.current_view_image = qimage_to_process
            qimage = qimage_to_process.convertToFormat(QImage.Format.Format_RGBA8888)
            
            ptr = qimage.bits()
            ptr.setsize(qimage.sizeInBytes())
            arr = np.array(ptr).reshape(qimage.height(), qimage.width(), 4)
            img = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
            
            h, w = img.shape[:2]
            border_size = int(max(h, w) * 0.1)
            padded_img = cv2.copyMakeBorder(
                img, border_size, border_size, border_size, border_size,
                cv2.BORDER_CONSTANT, value=[255, 255, 255]
            )
        except Exception as e:
            print(f"Image processing error: {e}")
            return
        
        self.image_label.set_image(qimage_to_process)
        codes = controller.process_image(padded_img)
        
        corrected_codes = [
            {
                'data': c['data'],
                'rect': (
                    c['rect'][0] - border_size,
                    c['rect'][1] - border_size,
                    c['rect'][2],
                    c['rect'][3]
                )
            }
            for c in codes
        ]
        
        self.image_label.set_codes(corrected_codes)
        
        self.crop_btn.setVisible(True)
        self.crop_btn.setEnabled(True)
        self.reset_view_btn.setVisible(True)
        
        if self.image_label.selected_index == -1:
            if corrected_codes:
                self.status_bar.showMessage(f"Found {len(corrected_codes)} Data Matrix code{'s' if len(corrected_codes) > 1 else ''}")
            else:
                self.status_bar.showMessage("No Data Matrix codes detected in image")
    
    def update_selection(self, text):
        """Update text input with selected code data"""
        self.text_input.setPlainText(text)
        if text:
            self.status_bar.showMessage(f"Selected code: {text}")
        else:
            self.status_bar.showMessage("Ready")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = MainWindow()
    window.show()
    sys.exit(app.exec())