"""
Menu graphique pour la selection d'exercice.
Affichage dans une fenetre OpenCV avec interface visuelle.
"""

import cv2
import numpy as np
from typing import Optional, List, Dict, Tuple


class ExerciseMenu:
    """
    Menu graphique pour selectionner un exercice.
    Interface visuelle avec OpenCV avec support de defilement.
    """
    
    def __init__(self, exercises: List[Dict]):
        """
        Initialise le menu graphique.
        
        Args:
            exercises: Liste des exercices disponibles
        """
        self.exercises = exercises
        self.selected_index = 0
        self.window_name = "VirtuCoach - Selection d'exercice"
        
        # Dimensions de la fenetre (augmentee)
        self.width = 900
        self.height = 700
        
        # Couleurs (BGR) - palette moderne
        self.bg_color = (245, 245, 245)
        self.header_color = (70, 130, 180)  # Bleu acier
        self.selected_color = (60, 180, 75)  # Vert moderne
        self.normal_color = (70, 70, 70)
        self.text_color = (255, 255, 255)
        self.hover_color = (100, 200, 100)
        self.accent_color = (255, 140, 0)  # Orange
        
        # Configuration du defilement
        self.scroll_offset = 0
        self.item_height = 70  # Reduit pour afficher plus d'exercices
        self.item_margin = 10
        self.items_visible = 7  # Nombre d'items visibles
        
        # Etat
        self.hovered_index = -1
        self.choice_made = False
        self.selected_exercise = None
        
    def _create_menu_frame(self) -> np.ndarray:
        """
        Cree une frame avec le menu des exercices.
        Supporte le defilement pour afficher tous les exercices.
        
        Returns:
            Frame numpy array
        """
        # Creer frame de fond
        frame = np.ones((self.height, self.width, 3), dtype=np.uint8)
        frame[:] = self.bg_color
        
        # Header avec gradient
        header_height = 100
        for i in range(header_height):
            alpha = i / header_height
            color = tuple(int(self.header_color[j] * (1 - alpha * 0.3)) for j in range(3))
            cv2.line(frame, (0, i), (self.width, i), color, 1)
        
        # Titre principal
        title = "VirtuCoach"
        subtitle = f"Choisissez votre exercice ({len(self.exercises)} disponibles)"
        
        cv2.putText(frame, title, (40, 50), cv2.FONT_HERSHEY_DUPLEX, 
                    1.8, self.text_color, 3, cv2.LINE_AA)
        cv2.putText(frame, subtitle, (40, 85), cv2.FONT_HERSHEY_SIMPLEX, 
                    0.7, (200, 200, 200), 1, cv2.LINE_AA)
        
        # Zone de defilement
        content_y_start = header_height + 20
        content_height = self.height - header_height - 80
        
        # Calculer les limites de defilement
        max_scroll = max(0, len(self.exercises) - self.items_visible)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))
        
        # Afficher les exercices visibles
        for idx in range(len(self.exercises)):
            # Position avec defilement
            display_idx = idx - self.scroll_offset
            
            # Verifier si l'item est visible
            if display_idx < 0 or display_idx >= self.items_visible:
                continue
            
            y = content_y_start + display_idx * (self.item_height + self.item_margin)
            
            ex = self.exercises[idx]
            
            # Determiner la couleur
            if idx == self.selected_index:
                color = self.selected_color
                border_color = self.accent_color
                border_width = 3
            elif idx == self.hovered_index:
                color = self.hover_color
                border_color = (150, 150, 150)
                border_width = 2
            else:
                color = self.normal_color
                border_color = (120, 120, 120)
                border_width = 1
            
            # Rectangle de l'exercice avec coins arrondis
            x1, y1 = 40, y
            x2, y2 = self.width - 40, y + self.item_height
            
            # Fond de l'item
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, -1)
            # Bordure
            cv2.rectangle(frame, (x1, y1), (x2, y2), border_color, border_width)
            
            # Badge numero avec fond circulaire
            badge_center = (x1 + 35, y1 + self.item_height // 2)
            cv2.circle(frame, badge_center, 20, self.accent_color, -1)
            cv2.circle(frame, badge_center, 20, (255, 255, 255), 2)
            
            number_text = f"{idx + 1}"
            text_size = cv2.getTextSize(number_text, cv2.FONT_HERSHEY_DUPLEX, 0.7, 2)[0]
            text_x = badge_center[0] - text_size[0] // 2
            text_y = badge_center[1] + text_size[1] // 2
            cv2.putText(frame, number_text, (text_x, text_y), 
                       cv2.FONT_HERSHEY_DUPLEX, 0.7, self.text_color, 2, cv2.LINE_AA)
            
            # Nom de l'exercice (principale)
            name = ex.get('name', 'Unknown')
            cv2.putText(frame, name, (x1 + 70, y1 + 30), 
                       cv2.FONT_HERSHEY_DUPLEX, 0.8, self.text_color, 2, cv2.LINE_AA)
            
            # Informations compactes
            primary_joint = ex.get('primary_joint', 'N/A')
            phases = ex.get('phases', [])
            camera = ex.get('camera_orientation', 'N/A')
            
            info_text = f"Joint: {primary_joint.title()}  |  Phases: {len(phases)}  |  Camera: {camera.title()}"
            cv2.putText(frame, info_text, (x1 + 70, y1 + 55), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1, cv2.LINE_AA)
        
        # Indicateur de defilement (si necessaire)
        if len(self.exercises) > self.items_visible:
            scroll_bar_x = self.width - 25
            scroll_bar_y_start = content_y_start
            scroll_bar_height = content_height - 20
            
            # Barre de fond
            cv2.rectangle(frame, (scroll_bar_x, scroll_bar_y_start), 
                         (scroll_bar_x + 10, scroll_bar_y_start + scroll_bar_height),
                         (180, 180, 180), -1)
            
            # Curseur de defilement
            scroll_ratio = self.scroll_offset / max_scroll if max_scroll > 0 else 0
            cursor_height = max(30, scroll_bar_height // len(self.exercises) * self.items_visible)
            cursor_y = scroll_bar_y_start + int((scroll_bar_height - cursor_height) * scroll_ratio)
            
            cv2.rectangle(frame, (scroll_bar_x, cursor_y), 
                         (scroll_bar_x + 10, cursor_y + cursor_height),
                         self.accent_color, -1)
        
        # Footer avec instructions
        footer_y = self.height - 60
        cv2.rectangle(frame, (0, footer_y), (self.width, self.height), (60, 60, 60), -1)
        
        instructions = [
            ("Clic / Entree", "Valider"),
            ("Fleches / W,S", "Naviguer"),
            ("Molette / +,-", "Defiler"),
            ("1-9", "Rapide"),
            ("Q / Echap", "Quitter")
        ]
        
        x_offset = 30
        for key, action in instructions:
            # Cle
            cv2.putText(frame, key, (x_offset, footer_y + 25), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.45, self.accent_color, 1, cv2.LINE_AA)
            # Action
            cv2.putText(frame, action, (x_offset, footer_y + 45), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1, cv2.LINE_AA)
            x_offset += 160
        
        return frame
    
    def _mouse_callback(self, event, x, y, flags, param):
        """
        Callback pour les evenements souris.
        Supporte le survol, le clic et le defilement avec la molette.
        """
        content_y_start = 120
        
        if event == cv2.EVENT_MOUSEMOVE:
            # Detecter le survol
            self.hovered_index = -1
            
            for idx in range(len(self.exercises)):
                display_idx = idx - self.scroll_offset
                
                if display_idx < 0 or display_idx >= self.items_visible:
                    continue
                
                y_item = content_y_start + display_idx * (self.item_height + self.item_margin)
                
                if 40 <= x <= self.width - 40 and y_item <= y <= y_item + self.item_height:
                    self.hovered_index = idx
                    break
        
        elif event == cv2.EVENT_LBUTTONDOWN:
            # Clic sur un exercice
            for idx in range(len(self.exercises)):
                display_idx = idx - self.scroll_offset
                
                if display_idx < 0 or display_idx >= self.items_visible:
                    continue
                
                y_item = content_y_start + display_idx * (self.item_height + self.item_margin)
                
                if 40 <= x <= self.width - 40 and y_item <= y <= y_item + self.item_height:
                    self.selected_index = idx
                    self.choice_made = True
                    self.selected_exercise = self.exercises[idx].get('name')
                    break
        
        elif event == cv2.EVENT_MOUSEWHEEL:
            # Defilement avec la molette (compatible Windows)
            # flags > 0: molette vers le haut (scroll up)
            # flags < 0: molette vers le bas (scroll down)
            delta = 1 if flags > 0 else -1
            
            if delta > 0:  # Molette vers le haut - scroll up
                self.scroll_offset = max(0, self.scroll_offset - 1)
                # Ajuster la selection si elle sort de la vue
                if self.selected_index < self.scroll_offset:
                    self.selected_index = self.scroll_offset
            else:  # Molette vers le bas - scroll down
                max_scroll = max(0, len(self.exercises) - self.items_visible)
                self.scroll_offset = min(max_scroll, self.scroll_offset + 1)
                # Ajuster la selection si elle sort de la vue
                if self.selected_index >= self.scroll_offset + self.items_visible:
                    self.selected_index = self.scroll_offset + self.items_visible - 1
    
    def show(self) -> Optional[str]:
        """
        Affiche le menu et attend la selection.
        Supporte navigation clavier, souris et molette.
        
        Returns:
            Nom de l'exercice selectionne ou None si annule
        """
        if not self.exercises:
            print("\n[ERROR] Aucun exercice disponible")
            return None
        
        # Creer la fenetre
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self.window_name, self.width, self.height)
        cv2.setMouseCallback(self.window_name, self._mouse_callback)
        
        print("\n" + "=" * 60)
        print("🖥️  Menu graphique ouvert - Selectionnez votre exercice")
        print("=" * 60)
        print("\nCommandes:")
        print("  • Cliquez sur un exercice pour le selectionner")
        print("  • Fleches Haut/Bas (ou W/S) pour naviguer")
        print("  • Molette de la souris pour defiler")
        print("  • +/- pour defilement rapide (Page Up/Down)")
        print("  • Entree ou Espace pour valider")
        print("  • Touches 1-9 pour selection rapide")
        print("  • Q ou Echap pour quitter")
        print()
        
        while not self.choice_made:
            # Creer et afficher la frame
            frame = self._create_menu_frame()
            cv2.imshow(self.window_name, frame)
            
            # Gerer les touches (compatible Windows et Linux)
            key = cv2.waitKey(50)
            key_masked = key & 0xFF
            
            if key_masked == 27 or key_masked == ord('q') or key_masked == ord('Q'):  # Echap ou Q
                print("👋 Selection annulee")
                cv2.destroyWindow(self.window_name)
                return None
            
            # Fleche haut (Windows: 2490368, Linux: 82, Clavier: W/w)
            elif key == 2490368 or key_masked == 82 or key_masked == ord('w') or key_masked == ord('W'):
                self.selected_index = (self.selected_index - 1) % len(self.exercises)
                # Ajuster le defilement pour suivre la selection
                if self.selected_index < self.scroll_offset:
                    self.scroll_offset = self.selected_index
                elif self.selected_index >= self.scroll_offset + self.items_visible:
                    self.scroll_offset = self.selected_index - self.items_visible + 1
            
            # Fleche bas (Windows: 2621440, Linux: 84, Clavier: S/s)
            elif key == 2621440 or key_masked == 84 or key_masked == ord('s') or key_masked == ord('S'):
                self.selected_index = (self.selected_index + 1) % len(self.exercises)
                # Ajuster le defilement pour suivre la selection
                if self.selected_index < self.scroll_offset:
                    self.scroll_offset = self.selected_index
                elif self.selected_index >= self.scroll_offset + self.items_visible:
                    self.scroll_offset = self.selected_index - self.items_visible + 1
            
            # Page Up - scroll rapide vers le haut
            elif key == 2162688 or key_masked == ord('-'):
                self.scroll_offset = max(0, self.scroll_offset - self.items_visible)
                self.selected_index = max(0, self.selected_index - self.items_visible)
            
            # Page Down - scroll rapide vers le bas
            elif key == 2228224 or key_masked == ord('+') or key_masked == ord('='):
                max_scroll = max(0, len(self.exercises) - self.items_visible)
                self.scroll_offset = min(max_scroll, self.scroll_offset + self.items_visible)
                self.selected_index = min(len(self.exercises) - 1, self.selected_index + self.items_visible)
            
            elif key_masked == 13 or key_masked == 32:  # Entree ou Espace
                self.choice_made = True
                self.selected_exercise = self.exercises[self.selected_index].get('name')
            
            elif ord('1') <= key_masked <= ord('9'):  # Touches numeriques
                num = key_masked - ord('0')
                if 1 <= num <= len(self.exercises):
                    self.selected_index = num - 1
                    self.choice_made = True
                    self.selected_exercise = self.exercises[self.selected_index].get('name')
        
        # Afficher l'exercice selectionne
        print(f"\n✅ Exercice selectionne: {self.selected_exercise}")
        
        # Animation de confirmation plus moderne
        for i in range(3):
            frame = self._create_menu_frame()
            
            # Overlay semi-transparent
            overlay = frame.copy()
            cv2.rectangle(overlay, (0, 0), (self.width, self.height), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            # Boîte de confirmation
            box_width = 600
            box_height = 200
            box_x = (self.width - box_width) // 2
            box_y = (self.height - box_height) // 2
            
            cv2.rectangle(frame, (box_x, box_y), (box_x + box_width, box_y + box_height),
                         self.selected_color, -1)
            cv2.rectangle(frame, (box_x, box_y), (box_x + box_width, box_y + box_height),
                         self.accent_color, 4)
            
            # Textes
            text1 = "Exercice selectionne:"
            text2 = self.selected_exercise
            text3 = f"Demarrage dans {3-i}..."
            
            # Centrer les textes
            text_x = box_x + 50
            
            cv2.putText(frame, text1, (text_x, box_y + 60), cv2.FONT_HERSHEY_DUPLEX, 
                       0.8, self.text_color, 2, cv2.LINE_AA)
            cv2.putText(frame, text2, (text_x, box_y + 110), cv2.FONT_HERSHEY_DUPLEX, 
                       1.2, (255, 255, 0), 3, cv2.LINE_AA)
            cv2.putText(frame, text3, (text_x, box_y + 160), cv2.FONT_HERSHEY_SIMPLEX, 
                       0.8, (200, 200, 200), 2, cv2.LINE_AA)
            
            cv2.imshow(self.window_name, frame)
            cv2.waitKey(1000)
        
        cv2.destroyWindow(self.window_name)
        return self.selected_exercise
