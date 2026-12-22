// BadTrack V1 Parametric Modular Sports-Goggle Mount (OpenSCAD)
// Recommended material: Matte Black PETG, 0.2 mm layer height, 35% gyroid infill (<18g total)
// Safety invariant: All eye camera & 850nm IR LED mounts remain strictly EXTERIOR to goggle lens.

$fn = 48;

// -------- Adjustable Parameters (mm) --------
goggle_rim_thickness = 4.2;   // Measure outer rim thickness of your transparent sports goggles
clip_width           = 16.0;
clip_depth           = 12.0;
wall                 = 2.2;

arm_length           = 34.0;  // Distance from lower outer rim to eye camera lens axis
arm_width            = 9.0;
arm_thickness        = 4.0;
eye_cam_pcb          = 10.5;  // OV2640 mini module outer square width
ir_led_diam          = 3.2;   // 3mm 850nm IR LED through-hole diameter

pov_base_w           = 26.0;  // V1 lightweight thumb POV camera saddle width
pov_base_d           = 18.0;
sync_led_diam        = 5.2;   // 5mm external high-brightness sync pulse LED

// Module 1: Exterior lower-rim clip with M2 lock nut recess
module goggle_rim_clip() {
    difference() {
        cube([clip_width, clip_depth + wall, goggle_rim_thickness + 2 * wall]);
        translate([-1, wall, wall])
            cube([clip_width + 2, clip_depth + 2, goggle_rim_thickness]);
        // M2 lock screw hole
        translate([clip_width / 2, wall + clip_depth * 0.55, -1])
            cylinder(d = 2.3, h = goggle_rim_thickness + 2 * wall + 2);
    }
    // Pivot lug for exterior eye camera arm
    translate([clip_width / 2 - 4, -8, 0])
        difference() {
            cube([8, 8, goggle_rim_thickness + 2 * wall]);
            translate([-1, 4, (goggle_rim_thickness + 2 * wall) / 2])
                rotate([0, 90, 0])
                    cylinder(d = 2.4, h = 10);
        }
}

// Module 2: Exterior adjustable single-eye 850nm IR camera + dual LED ring holder
module ir_eye_arm() {
    difference() {
        union() {
            // Pivot knuckle
            cylinder(d = arm_width, h = arm_thickness);
            // Tapered exterior arm
            translate([0, -arm_width / 2, 0])
                cube([arm_length, arm_width, arm_thickness]);
            // Camera + dual 850nm IR LED head
            translate([arm_length, 0, 0])
                cylinder(d = eye_cam_pcb + 9.0, h = arm_thickness + 2.0);
        }
        // Pivot M2 screw bore
        translate([0, 0, -1])
            cylinder(d = 2.4, h = arm_thickness + 2);
        // Central OV2640 lens aperture (850nm filter bonded to front recess)
        translate([arm_length, 0, -1])
            cylinder(d = 8.8, h = arm_thickness + 5);
        // Left & Right 850nm IR LED sockets (+/- 7.5 mm from lens center)
        for (dy = [-7.2, 7.2]) {
            translate([arm_length, dy, -1])
                cylinder(d = ir_led_diam, h = arm_thickness + 5);
        }
    }
}

// Module 3: Nose-bridge POV thumb camera saddle + Sync LED window
module bridge_pov_sync_mount() {
    difference() {
        union() {
            cube([pov_base_w, pov_base_d, wall + 2.0]);
            // Rear zip-tie / goggle bridge strap flange
            translate([3, pov_base_d - 3, -(wall + 4)])
                cube([pov_base_w - 6, 3, wall + 4]);
            // Front sync pulse LED shroud (visible to both POV edge & 3rd-person camera)
            translate([pov_base_w / 2, -3.5, (wall + 2.0) / 2])
                rotate([90, 0, 0])
                    cylinder(d = sync_led_diam + 3.2, h = 6.0);
        }
        // Sync LED bore
        translate([pov_base_w / 2, 2.0, (wall + 2.0) / 2])
            rotate([90, 0, 0])
                cylinder(d = sync_led_diam, h = 12.0);
        // Zip-tie retention slots for POV thumb camera
        for (x_off = [4.0, pov_base_w - 7.5]) {
            translate([x_off, 4.0, -1])
                cube([3.5, pov_base_d - 8.0, wall + 4.0]);
        }
    }
}

// Print-bed layout (all 3 parts flat, support-free)
goggle_rim_clip();
translate([28, 8, 0]) ir_eye_arm();
translate([0, 28, 0]) bridge_pov_sync_mount();
