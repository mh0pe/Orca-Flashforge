#include "Label.hpp"

// The original renderer references only this external static font object.
// A genuine wxFont is assigned after native application initialization.
// No Label method or font-selection behavior is replaced or credited.
wxFont Label::Head_12;
