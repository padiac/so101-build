// Raspberry Pi holder that hangs on the side of the trolley.
// It takes the clip of a two-part trolley box (MakerWorld, "RASKOG ... 2.0", liuhaier; not in this repo: its licence
// does not allow sharing). Only the joint is copied, by measuring that box; this plate replaces the box.
// Datum: lying on its back as printed. x = along the rim, centred; y = 0 at the top edge, down is negative; z = 0 the bed.
part = "plate";                    // "plate", "check_clip", "check_pi", "view" (the last three need clip="...stl")
clip = "";

// joint, measured on the box
wall_t = 6; shelf = 20;            // the clip's arm wraps this much wall, its lip sits right below
pocket_h = 20.2; pocket_w = 55.2; pocket_d = 5.1;       // lip 19.8 x 54.8 x 5
foot = 2.5; foot_from = 30;        // the wall below the rolled rim stands this much further in
// Raspberry Pi in its metal case. The case's own four screws hold it: they come from behind, through this plate, into the
// case. So the face is flat and the heads sink in, as on openscad-models/l298n_to_pi_adapter: only 1.5 mm of screw is lost.
pi = [85, 56]; holes = [[3.5,3.5],[3.5,52.5],[61.5,3.5],[61.5,52.5]];
pi_top = 50;                       // the clip's front arm ends 45 below the top edge; the case stands out past the board
screw = 3.4; head_d = 6; head_h = 3;
margin = 2; floor_t = 4.5; neck_w = 65; r = 4; e = 0.01; $fn = 48;

w = pi[0] + 2*margin; h = pi_top + pi[1] + margin;
pi0 = [-pi[0]/2, -pi_top - pi[1]];                       // USB-C edge down, USB and network to the right
top_z = foot + wall_t;

module rr(x0, y0, x1, y1, t, r=r) translate([x0,y0,0]) linear_extrude(t) offset(r) offset(delta=-r) square([x1-x0, y1-y0]);

module plate() difference() {
  union() {
    difference() {                                       // neck, with the round top edge the clip needs
      translate([0,0,foot]) rr(-neck_w/2, -44, neck_w/2, 0, wall_t, 2);
      translate([-neck_w/2-1, -2.5, top_z-2.5]) rotate([0,90,0]) difference() {
        translate([-3,0,0]) cube([3,3,neck_w+2]); cylinder(r=2.5, h=neck_w+2); }
    }
    rr(-neck_w/2, -h+10, neck_w/2, -foot_from, floor_t);
    rr(-neck_w/2, -45, neck_w/2, -foot_from, top_z, 2);
    rr(-w/2, -h, w/2, -45, floor_t);
  }
  translate([-pocket_w/2, -shelf-pocket_h, top_z-pocket_d]) cube([pocket_w, pocket_h, pocket_d+1]);
  for (p = holes) translate([pi0.x+p.x, pi0.y+p.y, -1]) { cylinder(d=screw, h=30); cylinder(d=head_d, h=head_h+1); }
  for (k = [0:2]) translate([pi0.x+10+k*15.5, pi0.y+10, -1]) rr(0, 0, 11, 36, 20, 3);          // air, and cable ties
  translate([pi0.x+67, pi0.y+10, -1]) rr(0, 0, 11, 36, 20, 3);
}
module theclip() multmatrix([[-1,0,0,27.4],[0,0,1,-70],[0,1,0,top_z-17.5],[0,0,0,1]]) scale(.1) import(clip);   // hooked in and seated
module theboard() translate([pi0.x-1.5, pi0.y-1.5, floor_t]) cube([88, 59, 25]);      // the case, size guessed
if (part == "plate") plate();
if (part == "check_clip") intersection() { plate(); theclip(); }
if (part == "check_pi") intersection() { union(){plate(); theclip();} theboard(); }
if (part == "view") { color("orange") plate(); color("silver") theclip(); color("green") theboard(); }
